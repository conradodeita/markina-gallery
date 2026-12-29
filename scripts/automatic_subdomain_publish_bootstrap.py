"""Load the selective recovery API staging channel from the current main SHA."""

import os
import re
import socket

# Same pinned-loader boundary as the existing wallet channel, separate entry point.
import subprocess
import sys
import types

ROOT = "/opt/markina-gallery"
ALLOWED = (
    "first_access_release_models",
    "recovery_stage_host",
    "automatic_subdomain_stage_host",
    "automatic_subdomain_publish_host",
    "automatic_subdomain_publish",
    "automatic_subdomain_edge",
    "first_access_publish_host",
    "first_access_stage_host",
    "signup_operational_worker",
    "signup_operational_probes",
    "automatic_subdomain_stage_models",
    "automatic_subdomain_inventory",
    "recovery_release_models",
    "selective_api_oracle_edge",
    "selective_api_managed_proxy_host",
    "signup_operational_environment",
    "signup_operational_inventory",
    "signup_operational_proxy",

    "credit_catalog_0137_approval",
    "credit_catalog_0137_contract",
    "global_postgresql_publication_caller",
    "login_photo_release_contract",
    "login_photo_release_execute",
    "login_photo_release_inventory",
    "login_photo_release_oneoff",
    "owner_wallet_release_docker",
    "owner_wallet_release_journal",
    "owner_wallet_release_preflight",
    "owner_wallet_release_stage",
    "post_b1_ui_release",
    "selective_api_oracle_stage",
    "selective_api_proxy_bundle",
    "selective_api_proxy_config",
    "selective_api_stage",
    "selective_api_stage_host",
    "selective_api_stage_models",
    "selective_api_webhook_cutover",
    "selective_recovery_0138_inventory",
    "web_only_release_approval",
    "web_only_release_contract",
    "web_only_release_host",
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
        caller = types.ModuleType("selective_api_stage_pinned_loader")
        exec(compile(git("cat-file", "blob", sha + ":scripts/global_postgresql_publication_caller.py"),  # noqa: S102 - reviewed SHA
                     "<tenant-wildcard-pinned-loader>", "exec"), caller.__dict__)
        caller.MODULES = tuple(dict.fromkeys((*caller.MODULES, *ALLOWED)))
        with caller.pinned_scripts(sha, read=git):
            from scripts.automatic_subdomain_publish_host import main as entry

            return entry(sha)
    except Exception:  # noqa: BLE001 - suppress host details
        print('{"status":"refused","error":"automatic_publish_bootstrap_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
