"""Run the explicit upload-publication support from the verified main SHA."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import types

ROOT = "/opt/markina-gallery"
ALLOWED = (
    "global_postgresql_publication_caller", "owner_wallet_release_docker", "owner_wallet_release_journal", "owner_wallet_release_preflight",
    "owner_wallet_release_stage", "web_only_release_contract", "web_only_release_approval",
    "web_only_release_host", "login_photo_release_contract", "login_photo_release_inventory",
    "login_photo_release_approval", "login_photo_release_host", "login_photo_release_oneoff",
    "login_photo_release_execute", "prepare_public_upload_index_overlay", "public_upload_index_stage",
    "public_upload_index_docker", "public_upload_0135_approval", "public_upload_0135_execute",
    "public_upload_0135_host", "public_upload_0135_recovery",
)


def git(*args):
    return subprocess.check_output(
        ["/usr/bin/git", "-c", "safe.directory=" + ROOT, "-C", ROOT, *args],
        stderr=subprocess.DEVNULL, timeout=30, env={"PATH": "/usr/bin:/bin", "HOME": "/root"},
    )


def main():
    try:
        if len(sys.argv) != 2 or not re.fullmatch(r"[0-9a-f]{40}", sys.argv[1]):
            return 1
        sha = sys.argv[1]
        origins = {b"https://github.com/conradodeita/markina-gallery.git",
                   b"git@github.com:conradodeita/markina-gallery.git",
                   b"ssh://git@github.com/conradodeita/markina-gallery.git"}
        if (os.geteuid() != 0 or os.getegid() != 0 or socket.gethostname().split(".")[0] != "clearbudget-vnic"
                or git("remote", "get-url", "origin").strip() not in origins
                or git("ls-remote", "origin", "refs/heads/main").decode().split() != [sha, "refs/heads/main"]):
            return 1
        caller = types.ModuleType("public_upload_pinned_loader")
        source = git("cat-file", "blob", sha + ":scripts/global_postgresql_publication_caller.py")
        exec(compile(source, "<public-upload-loader>", "exec"), caller.__dict__)  # noqa: S102 -- verified Git SHA
        caller.MODULES = tuple(dict.fromkeys((*caller.MODULES, *ALLOWED)))
        with caller.pinned_scripts(sha, read=git):
            from scripts.public_upload_0135_host import main as entry

            return entry(expected_support_sha=sha)
    except Exception:  # noqa: BLE001 - prevent credentials/config from reaching output
        print('{"status":"refused","error":"public_upload_bootstrap_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
