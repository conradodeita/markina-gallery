"""Load the fixed tenant wildcard API publisher from the current main SHA."""

import os
import re
import socket

# Same pinned-loader boundary as the existing wallet channel, separate entry point.
import subprocess
import sys
import types

ROOT = "/opt/markina-gallery"
ALLOWED = (
    "global_postgresql_publication_caller", "owner_wallet_release_docker",
    "owner_wallet_release_journal", "owner_wallet_release_preflight", "owner_wallet_release_stage",
    "web_only_release_contract", "web_only_release_approval", "web_only_release_host",
    "login_photo_release_contract", "login_photo_release_inventory",
    "login_photo_release_approval", "login_photo_release_host",
    "login_photo_release_oneoff", "login_photo_release_execute",
    "preview_adjustment_0135_contract", "preview_adjustment_0135_approval",
    "preview_adjustment_0135_host", "preview_adjustment_0135_runtime",
    "facial_concurrency_0135_contract", "facial_concurrency_0135_runtime", "facial_concurrency_0135_host",
    "credit_catalog_0137_contract", "credit_catalog_0137_artifacts",
    "credit_catalog_0137_inventory", "credit_catalog_0137_approval",
    "credit_catalog_0137_runtime", "credit_catalog_0137_execute", "credit_catalog_0137_host",
    "credit_catalog_0137_oneoff",
    "tenant_signup_0138_contract", "tenant_signup_0138_artifacts", "tenant_signup_0138_runtime",
    "tenant_wildcard_artifact", "tenant_wildcard_publication", "tenant_wildcard_rehearsal",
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
        caller = types.ModuleType("tenant_wildcard_pinned_loader")
        exec(compile(git("cat-file", "blob", sha + ":scripts/global_postgresql_publication_caller.py"),  # noqa: S102 - reviewed SHA
                     "<tenant-wildcard-pinned-loader>", "exec"), caller.__dict__)
        caller.MODULES = tuple(dict.fromkeys((*caller.MODULES, *ALLOWED)))
        with caller.pinned_scripts(sha, read=git):
            from scripts.tenant_wildcard_publication import main as entry

            return entry(sha)
    except Exception:  # noqa: BLE001 - suppress host details
        print('{"status":"refused","error":"tenant_wildcard_bootstrap_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
