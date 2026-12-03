"""Renderiza transporte efêmero local do runner; nunca imprime o token."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from scripts.global_postgresql_publication_caller import parse_request, require


def render(destination, environment):
    selectors = {"compatibility": environment["B1_COMPATIBILITY"]} if environment.get("B1_COMPATIBILITY") else {
        "candidate": environment["B1_CANDIDATE"], "program": environment["B1_PROGRAM"]}
    request = parse_request(json.dumps({"sha": environment["GITHUB_SHA"], **selectors,
        "run_id": int(environment["GITHUB_RUN_ID"]), "attempt": int(environment["GITHUB_RUN_ATTEMPT"]),
        "token": environment["GITHUB_TOKEN"]}).encode())
    source = Path(__file__).with_name("launch_global_postgresql_publication.sh").read_text(encoding="utf-8")
    marker = "\n__PYP_B1_REQUEST_JSON__\n"
    require(source.count(marker) == 1 and source.endswith("\nPYP_B1_REQUEST\n"))
    # JSON encoding keeps control characters/newlines out of the shell stream.
    payload = source.replace(marker, "\n" + json.dumps(request, ensure_ascii=True) + "\n")
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def main():
    try:
        require(len(sys.argv) == 2)
        render(sys.argv[1], os.environ)
    except Exception:  # noqa: BLE001 - no request/token/environment values in errors
        print("b1_publication_transport_refused", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
