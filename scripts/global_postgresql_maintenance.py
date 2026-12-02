"""Candidata Nginx privada em memória; não aplica arquivos ou recarrega proxy."""
import hashlib
import re
from dataclasses import dataclass, field


class MaintenanceError(ValueError):
    pass


@dataclass(frozen=True, repr=False)
class MaintenanceCandidate:
    _payload: bytes = field(repr=False)
    _original_hash: str = field(repr=False)
    _server_hash: str = field(repr=False)

    def __repr__(self):
        return "MaintenanceCandidate(private_payload=True, applied=False)"

    @property
    def payload(self):
        return self._payload

    @property
    def summary(self):
        return {"original_sha256": self._original_hash,
                "server_sha256": self._server_hash,
                "candidate_sha256": hashlib.sha256(self._payload).hexdigest(),
                "applied": False, "maintenance_verified": False}


def prepare_maintenance(root_config, server_config, *, root_sha256, server_sha256):
    """Preserve the existing root configuration instead of writing an old template."""
    try:
        if (not isinstance(root_config, bytes) or not isinstance(server_config, bytes)
                or not 0 < len(root_config) <= 1024 * 1024
                or not 0 < len(server_config) <= 1024 * 1024
                or hashlib.sha256(root_config).hexdigest() != root_sha256
                or hashlib.sha256(server_config).hexdigest() != server_sha256):
            raise MaintenanceError("b1_maintenance_source_unverified")
        root, server = root_config.decode("utf-8"), server_config.decode("utf-8")
        include = re.compile(r"(?m)^[ \t]*include[ \t]+/etc/nginx/conf\.d/\*\.conf[ \t]*;[ \t]*$")
        root_includes = re.findall(r"(?m)^[ \t]*include[ \t]+([^;\n]+);", root)
        # No guessed paths or unexpected server/includes can escape the guard.
        if (len(include.findall(root)) != 1 or re.search(r"\bserver\s*\{", root)
                or len(re.findall(r"(?m)^[ \t]*server\s*\{", server)) != 1
                or re.search(r"(?m)^[ \t]*include\b", server)
                or any(path.strip() not in {"/etc/nginx/mime.types", "/etc/nginx/conf.d/*.conf"}
                       for path in root_includes)
                or "return 503" in server or "\x00" in root + server):
            raise MaintenanceError("b1_maintenance_configuration_unsupported")
        # Same health exception and 503 rule as the historical 0090 operator.
        guarded = re.sub(r"(?m)^([ \t]*server\s*\{)",
                         r'\1\n    if ($uri !~ "^/(healthz|api/health)$") { return 503; }',
                         server, count=1)
        candidate = include.sub(lambda _match: guarded, root, count=1).encode("utf-8")
        return MaintenanceCandidate(candidate, root_sha256, server_sha256)
    except MaintenanceError:
        raise
    except Exception:  # noqa: BLE001 - never expose private source in decode/parse errors
        raise MaintenanceError("b1_maintenance_preparation_failed") from None
