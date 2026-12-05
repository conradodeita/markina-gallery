"""Manifesto pós-B1 usa allowlist exata própria e o formato de bundle existente."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.global_postgresql_backup_release import (
    create_release_manifest,
    render_release_manifest_review_summary,
    verify_release_manifest,
)
from scripts.global_postgresql_publication_program import require
from scripts.post_b1_ui_release import PUBLISHED_B1_SHA

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "openspec/changes/add-post-b1-ui-release/release-paths.json"


def allowed_paths():
    data = json.loads(ALLOWLIST.read_text(encoding="utf8"))
    paths = data.get("paths")
    require(set(data) == {"base_sha", "paths"} and data["base_sha"] == PUBLISHED_B1_SHA
        and isinstance(paths, list) and paths and len(paths) == len(set(paths))
        and all(isinstance(p, str) and p and "\\" not in p and not p.startswith("/")
                and not any(x in {"", ".", ".."} for x in p.split("/")) for p in paths))
    return frozenset(paths)


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("operation", choices=("create", "verify", "review"))
    parser.add_argument("--sha", required=True)
    parser.add_argument("--run-id", required=True, type=int)
    parser.add_argument("--ci-run-id", required=True, type=int)
    parser.add_argument("--ci-run-attempt", required=True, type=int)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args(argv)
    options = {"root": ROOT, "target_sha": args.sha, "run_id": args.run_id,
               "ci_run_id": args.ci_run_id, "ci_run_attempt": args.ci_run_attempt, "allowed_paths": allowed_paths()}
    if args.operation == "create":
        manifest = create_release_manifest(base_sha=PUBLISHED_B1_SHA, **options)
        # Exclusive destination: do not replace a prior evidence file.
        with args.manifest.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(manifest, stream, sort_keys=True)
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf8"))
    require(manifest.get("base_sha") == PUBLISHED_B1_SHA)
    if args.operation == "review":
        print(render_release_manifest_review_summary(manifest=manifest, **options).replace(
            "manifesto B1 verificado", "manifesto pós-B1 verificado"))
    else:
        digest = verify_release_manifest(manifest=manifest, **options)
        print("release_manifest_sha256=" + digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
