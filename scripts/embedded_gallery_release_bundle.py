"""Manifesto do candidato de autenticação incorporada, sem acesso a produção."""

import argparse
import hashlib
import json
import re
from pathlib import Path

FILES = frozenset({
    "api.tar.gz", "web.tar.gz", "worker.tar.gz", "migrate.tar.gz",
    "nginx.conf", "migration-0139.sql",
})
FROM = "20261213_0138"
TO = "20261230_0139"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder, sha):
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("SHA inválido")
    paths = {path.name: path for path in folder.iterdir()}
    if set(paths) - {"manifest.json"} != FILES:
        raise ValueError("Conjunto de artefatos inválido")
    if any(path.is_symlink() or not path.is_file() or not path.stat().st_size for path in paths.values()):
        raise ValueError("Artefato inválido")
    return {
        "sha": sha, "platform": "linux/arm64", "schema_from": FROM, "schema_to": TO,
        "files": {name: digest(paths[name]) for name in sorted(FILES)},
    }


def seal(folder, sha):
    contents = inventory(folder, sha)
    manifest = folder / "manifest.json"
    with manifest.open("x", encoding="ascii", newline="\n") as stream:
        json.dump(contents, stream, sort_keys=True, indent=2)
        stream.write("\n")


def verify(folder, sha, expected):
    manifest = folder / "manifest.json"
    observed = inventory(folder, sha)
    if digest(manifest) != expected or json.loads(manifest.read_bytes()) != observed:
        raise ValueError("Fingerprint ou conteúdo do pacote divergente")
    return observed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("seal", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("sha")
    parser.add_argument("--fingerprint")
    args = parser.parse_args()
    if args.operation == "seal":
        seal(args.directory, args.sha)
        print(digest(args.directory / "manifest.json"))
    else:
        verify(args.directory, args.sha, args.fingerprint)


if __name__ == "__main__":
    main()
