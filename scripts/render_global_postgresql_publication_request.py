"""Renderiza transporte efêmero local do runner; nunca imprime o token."""
from __future__ import annotations

import json
import os
import re
import sys

from scripts.global_postgresql_publication_caller import parse_request, require


def render(destination, environment):
    mode = environment.get("B1_PREFLIGHT_ONLY", "false")
    require(mode in {"true", "false"})
    selectors = {"compatibility": environment["B1_COMPATIBILITY"]} if environment.get("B1_COMPATIBILITY") else {
        "candidate": environment["B1_CANDIDATE"], "program": environment["B1_PROGRAM"]}
    require(not environment.get("B1_COMPATIBILITY") or mode == "false")
    if mode == "true":
        selectors["preflight"] = True
    request = parse_request(json.dumps({"sha": environment["GITHUB_SHA"], **selectors,
        "run_id": int(environment["GITHUB_RUN_ID"]), "attempt": int(environment["GITHUB_RUN_ATTEMPT"]),
        "token": environment["GITHUB_TOKEN"]}).encode())
    # The forced-command wrapper owns executable source; client sends data only.
    payload = json.dumps(request, ensure_ascii=True) + "\n"
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(payload)


def verify_receipt(raw, environment):
    """An SSH success without a complete bound receipt must fail the workflow."""
    require(isinstance(raw, str) and len(raw.encode('utf-8')) <= 131072)
    compatibility = bool(environment.get('B1_COMPATIBILITY'))
    mode = environment.get('B1_PREFLIGHT_ONLY', 'false')
    require(mode in {'true', 'false'} and (not compatibility or mode == 'false'))
    preflight = mode == 'true'
    marker = ('b1_facial_compatibility_receipt=' if compatibility else
              'b1_publication_preflight_receipt=' if preflight else 'b1_publication_receipt=')
    lines = [line for line in raw.splitlines() if line.strip()]
    require(len(lines) == 1 and lines[0].startswith(marker))

    def unique(pairs):
        value = {}
        for key, entry in pairs:
            require(key not in value)
            value[key] = entry
        return value

    value = json.loads(lines[0][len(marker):], object_pairs_hook=unique)
    require(isinstance(value, dict))
    sha = environment['GITHUB_SHA']
    require(re.fullmatch(r'[a-f0-9]{40}', sha)
            and int(environment['GITHUB_RUN_ID']) > 0 and environment['GITHUB_RUN_ATTEMPT'] == '1')
    if compatibility:
        roles = {'face-search-worker', 'face-index-worker', 'face-maintenance-worker'}
        provenance = value.get('provenance', {})
        require(value.get('status') == 'validated' and value.get('cleanup') == 'verified'
                and value.get('schema_head') == '20261201_0133'
                and provenance == {'sha': sha, 'run_id': int(environment['GITHUB_RUN_ID']),
                                   'attempt': int(environment['GITHUB_RUN_ATTEMPT'])}
                and type(provenance.get('run_id')) is int and type(provenance.get('attempt')) is int
                and set(value.get('images', {})) == roles and set(value.get('proofs', {})) == roles)
        for role in roles:
            proof = value['proofs'][role]
            require(re.fullmatch(r'sha256:[a-f0-9]{64}', value['images'][role])
                    and proof.get('schema_head') == '20261201_0133' and proof.get('empty_claim') is True
                    and type(proof.get('tables')) is int and proof['tables'] > 0)
    else:
        require(re.fullmatch(r'[a-f0-9]{64}', environment['B1_PROGRAM'])
                and value.get('phase') == ('preflight_verified' if preflight else 'published_verified') and value.get('sha') == sha
                and value.get('fingerprint') == environment['B1_PROGRAM'])
        if preflight:
            require(value.get('read_only') is True and value.get('provenance') == {
                'sha': sha, 'run_id': int(environment['GITHUB_RUN_ID']), 'attempt': 1}
                and type(value['provenance']['run_id']) is int and type(value['provenance']['attempt']) is int)
    return value


def main():
    try:
        if len(sys.argv) == 3 and sys.argv[1] == '--verify-receipt':
            with open(sys.argv[2], encoding='utf-8') as stream:
                verify_receipt(stream.read(131073), os.environ)
            print('b1_workflow_receipt_verified=true')
        else:
            require(len(sys.argv) == 2)
            render(sys.argv[1], os.environ)
    except Exception:  # noqa: BLE001 - no request/token/environment values in errors
        print("b1_publication_transport_refused", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
