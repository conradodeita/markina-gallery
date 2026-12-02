import hashlib

import pytest

from scripts.global_postgresql_maintenance import MaintenanceError, prepare_maintenance

ROOT = b"worker_processes 1;\nevents {}\nhttp {\ninclude /etc/nginx/conf.d/*.conf;\n}\n"
SERVER = b"server {\n listen 8080;\n location / { return 200; }\n}\n"


def prepare(root=ROOT, server=SERVER, **overrides):
    args = {"root_sha256": hashlib.sha256(root).hexdigest(),
            "server_sha256": hashlib.sha256(server).hexdigest()}
    return prepare_maintenance(root, server, **(args | overrides))


def test_preserves_root_directives_and_server_bytes_with_single_guard():
    result = prepare()
    guarded = SERVER.replace(b"server {", b'server {\n    if ($uri !~ "^/(healthz|api/health)$") { return 503; }', 1)
    assert result.payload == ROOT.replace(b"include /etc/nginx/conf.d/*.conf;", guarded)
    assert result.summary["applied"] is result.summary["maintenance_verified"] is False
    assert "listen" not in repr(result)


def test_source_hash_is_mandatory():
    with pytest.raises(MaintenanceError, match="source_unverified"):
        prepare(root_sha256="a" * 64)


@pytest.mark.parametrize("server", [SERVER * 2, b"not-a-server", SERVER + b"include /private;\n",
                                    SERVER.replace(b"return 200", b"return 503")])
def test_ambiguous_or_already_guarded_config_refused(server):
    with pytest.raises(MaintenanceError):
        prepare(server=server)


def test_unknown_private_source_not_exposed_on_decode_error():
    with pytest.raises(MaintenanceError) as error:
        prepare(server=b"\xffsynthetic-secret")
    assert str(error.value) == "b1_maintenance_preparation_failed"


def test_additional_server_include_cannot_bypass_guard():
    with pytest.raises(MaintenanceError):
        prepare(root=ROOT.replace(b"http {", b"http {\n include /private/extra.conf;"))
