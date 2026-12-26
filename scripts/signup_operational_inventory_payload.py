"""Build the reviewed, read-only signup inventory program for SSH standard input."""

import json
from pathlib import Path

MODULES = (
    "selective_recovery_0138_inventory",
    "selective_api_proxy_config",
    "selective_api_proxy_bundle",
    "selective_api_webhook_cutover",
    "selective_api_stage_models",
    "signup_operational_environment",
    "signup_operational_inventory",
)
ENTRY = """
import json
import re
import socket
import sys
import types

try:
    support = sys.argv[1]
    if not re.fullmatch(r"[0-9a-f]{40}", support) or socket.gethostname().split(".")[0] != "clearbudget-vnic":
        raise ValueError("inventory_scope")
    package = types.ModuleType("scripts")
    package.__path__ = []
    sys.modules["scripts"] = package
    for name, source in modules:
        module = types.ModuleType("scripts." + name)
        sys.modules[module.__name__] = module
        exec(compile(source, "<reviewed inventory module>", "exec"), module.__dict__)
    from scripts.selective_recovery_0138_inventory import HTTP, canonical_hash, docker, status
    from scripts.signup_operational_inventory import project_signup_release
    before, _ = project_signup_release(docker)
    http = {url: status(url) for url in HTTP}
    after, _ = project_signup_release(docker)
    if http != HTTP or before != after:
        raise ValueError("inventory_changed")
    receipt = {"support_sha": support, "services": before["services"], "http": http}
    print(json.dumps({"status": "signup_inventory_verified", **receipt,
                      "fingerprint": before["fingerprint"], "receipt_hash": canonical_hash(receipt)}, sort_keys=True))
except Exception:
    print('{"status":"refused","error":"signup_inventory_unavailable"}')
    sys.exit(1)
"""


def program(root: Path) -> str:
    sources = [(name, (root / "scripts" / (name + ".py")).read_text(encoding="utf-8")) for name in MODULES]
    return f"modules = {json.dumps(sources, ensure_ascii=True)}\n{ENTRY}"


if __name__ == "__main__":
    print(program(Path(__file__).resolve().parents[1]))
