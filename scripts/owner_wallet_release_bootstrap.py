"""Load only the code from a reviewed main SHA on the Oracle host."""

import os
import re
import socket
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path("/opt/markina-gallery")
ALLOWED = (
    "global_postgresql_publication_caller",
    "owner_wallet_release_approval",
    "owner_wallet_release_docker",
    "owner_wallet_release_entry",
    "owner_wallet_release_journal",
    "owner_wallet_release_preflight",
    "owner_wallet_release_stage",
)


def git(*args):
    return subprocess.check_output(
        ["/usr/bin/git", "-c", f"safe.directory={ROOT}", "-C", str(ROOT), *args],
        stderr=subprocess.DEVNULL, timeout=30, env={"PATH": "/usr/bin:/bin", "HOME": "/root"},
    )


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"[0-9a-f]{40}", sys.argv[1]):
        return 1
    target = sys.argv[1]
    origins = {b"https://github.com/conradodeita/markina-gallery.git",
               b"git@github.com:conradodeita/markina-gallery.git",
               b"ssh://git@github.com/conradodeita/markina-gallery.git"}
    try:
        if (os.geteuid() != 0 or os.getegid() != 0 or socket.gethostname().split(".")[0] != "clearbudget-vnic"
                or git("remote", "get-url", "origin").strip() not in origins
                or git("ls-remote", "origin", "refs/heads/main").decode().split()
                != [target, "refs/heads/main"]):
            return 1
        caller = types.ModuleType("wallet_release_pinned_loader")
        path = f"{target}:scripts/global_postgresql_publication_caller.py"
        exec(compile(git("cat-file", "blob", path), "<wallet-release-pinned-loader>", "exec"),  # noqa: S102 - exact integrated SHA
             caller.__dict__)
        caller.MODULES = tuple(dict.fromkeys((*caller.MODULES, *ALLOWED)))
        with caller.pinned_scripts(target, read=git):
            from scripts.owner_wallet_release_entry import main as entry

            return entry(expected_support_sha=target)
    except Exception:  # noqa: BLE001 - suppress host and Git implementation details
        print('{"status":"refused","error":"wallet_release_bootstrap_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
