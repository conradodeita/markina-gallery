"""Runner transport, exclusive request file and bound sanitized receipt."""
from __future__ import annotations

import json
import os
import sys

from scripts.global_postgresql_publication_caller import parse_request, require


def render(destination, env):
    mode = env.get("POST_B1_PREFLIGHT_ONLY", "false")
    require(mode in {"true", "false"})
    value = {"sha": env["GITHUB_SHA"], "run_id": int(env["GITHUB_RUN_ID"]),
             "attempt": int(env["GITHUB_RUN_ATTEMPT"]), "token": env["GITHUB_TOKEN"]}
    if env.get("POST_B1_COMPATIBILITY"):
        require(mode == "false")
        value["compatibility"] = env["POST_B1_COMPATIBILITY"]
    else:
        value.update(candidate=env["POST_B1_CANDIDATE"], program=env["POST_B1_PROGRAM"])
        if mode == "true": value["preflight"] = True
    recovery_mode = env.get("POST_B1_RECOVERY_MODE")
    if recovery_mode:
        require(not env.get("POST_B1_COMPATIBILITY") and mode == "false")
        from scripts import global_postgresql_publication_caller as transport
        from scripts.post_b1_ui_caller import parse_post_b1_request

        value.update(recovery_mode=recovery_mode, failed_run_id=int(env["POST_B1_FAILED_RUN_ID"]))
        if recovery_mode == "apply":
            value["recovery_fingerprint"] = env["POST_B1_RECOVERY_FINGERPRINT"]
        payload = json.dumps(value).encode()
        parse_post_b1_request(payload, transport)
    else:
        payload = json.dumps(value).encode()
        parse_request(payload)
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)


def verify_receipt(raw, env):
    require(len(raw.encode()) <= 131072)
    lines = [line for line in raw.splitlines() if line.strip()]
    require(len(lines) == 1 and lines[0].startswith("post_b1_ui_receipt="))
    def unique(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value)
            value[key] = item
        return value
    result = json.loads(lines[0].split("=", 1)[1], object_pairs_hook=unique)
    require(result["sha"] == env["GITHUB_SHA"] and result["provenance"] == {
        "sha": env["GITHUB_SHA"], "run_id": int(env["GITHUB_RUN_ID"]), "attempt": int(env["GITHUB_RUN_ATTEMPT"])})
    if env.get("POST_B1_COMPATIBILITY"):
        require(result["status"] == "validated" and result["schema_head"] == "20261204_0134"
                and result["cleanup"] == "verified")
        roles = {"face-search-worker", "face-index-worker", "face-maintenance-worker"}
        require(set(result["images"]) == roles and set(result["proofs"]) == roles)
        import re
        for role in roles:
            proof = result["proofs"][role]
            require(re.fullmatch(r"sha256:[a-f0-9]{64}", result["images"][role])
                    and proof["schema_head"] == "20261204_0134"
                    and type(proof["tables"]) is int and proof["tables"] > 0
                    and proof["empty_claim"] is True)
    elif env.get("POST_B1_RECOVERY_MODE"):
        mode = env["POST_B1_RECOVERY_MODE"]
        require(mode in {"inventory", "apply"})
        if mode == "inventory":
            from scripts.global_postgresql_publication_caller import hex_value

            require(result["phase"] == "recovery_inventory_verified"
                    and hex_value(result["fingerprint"])
                    and type(result["candidate_count"]) is int and 0 <= result["candidate_count"] <= 4)
        else:
            require(result["phase"] == "recovered_verified"
                    and result["fingerprint"] == env["POST_B1_RECOVERY_FINGERPRINT"])
    else:
        phase = "preflight_verified" if env.get("POST_B1_PREFLIGHT_ONLY") == "true" else "published_verified"
        require(result["phase"] == phase and result["fingerprint"] == env["POST_B1_PROGRAM"])
    return result


def main():
    from pathlib import Path
    if len(sys.argv) == 3 and sys.argv[1] == "--verify-receipt":
        verify_receipt(Path(sys.argv[2]).read_text(encoding="utf8"), os.environ)
    elif len(sys.argv) == 2:
        render(sys.argv[1], os.environ)
    else:
        raise ValueError("post_b1_transport_arguments_invalid")


if __name__ == "__main__":
    main()
