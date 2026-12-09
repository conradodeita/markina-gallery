"""Bind the source-only facial operation to main CI and a reviewed production run."""

import json
import os
import re
import sys

from scripts import global_postgresql_publication_caller as transport
from scripts.facial_concurrency_0135_contract import (
    ORIGINALS,
    PRODUCT,
    Refusal,
    digest,
    git,
    require,
)
from scripts.facial_concurrency_0135_runtime import STATE, Host
from scripts.login_photo_release_execute import ensure_root
from scripts.owner_wallet_release_journal import ReleaseJournal

WORKFLOW = ".github/workflows/facial-concurrency-0135-publication.yml"
OPERATIONS = {"prepare", "inventory", "publish", "recovery-inventory", "recover"}
HEX = re.compile(r"[a-f0-9]{64}")


def validate_request(request, sha):
    require(set(request) == {"support_sha", "run_id", "token", "operation", "release", "approval"}
            and request["support_sha"] == sha and type(request["run_id"]) is int and request["run_id"] > 0
            and isinstance(request["token"], str) and request["token"]
            and request["operation"] in OPERATIONS, "request_invalid")
    operation, release, approval = (request[key] for key in ("operation", "release", "approval"))
    require(isinstance(release, str) and isinstance(approval, str), "fingerprints_invalid")
    if operation in {"prepare", "inventory"}:
        require(release == approval == "none", "preparation_request_invalid")
    elif operation == "publish":
        require(HEX.fullmatch(release) and release == approval, "publication_request_invalid")
    elif operation == "recovery-inventory":
        require(HEX.fullmatch(release) and approval == "none", "recovery_inventory_request_invalid")
    else:
        require(HEX.fullmatch(release) and HEX.fullmatch(approval) and release != approval,
                "recovery_request_invalid")


class Approval(transport.GitHubApproval):
    def __init__(self, request):
        super().__init__({"sha": request["support_sha"], "program": request["approval"],
                          "run_id": request["run_id"], "token": request["token"]})
        self.selection = request

    def validate(self):
        self._validated = False
        request = self.selection
        transport.retry_api_read(lambda: self._ci.verify_remote(self._sha, request["token"]))
        git("merge-base", "--is-ancestor", PRODUCT, self._sha)
        git("diff", "--quiet", PRODUCT, self._sha, "--", "backend", "frontend", "docker")
        run = self.get(f"/actions/runs/{request['run_id']}")
        title = f"Facial concurrency 0135 {request['operation']} {request['release']} {request['approval']}"
        require(run.get("head_sha") == self._sha and run.get("head_branch") == "main"
                and run.get("head_repository", {}).get("full_name") == transport.REPOSITORY
                and run.get("path") == WORKFLOW and run.get("event") == "workflow_dispatch"
                and run.get("run_attempt") == 1 and run.get("status") == "in_progress"
                and run.get("display_title") == title, "workflow_run_invalid")
        self._review(request["run_id"], "production")
        self._fingerprints = {request["operation"]: request["approval"]}
        self._validated = True
        self.check()

    def check(self):
        self.authorize(self.selection["operation"], self._sha, self.selection["approval"])


def read_manifest():
    path = STATE / (PRODUCT + ".json")
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == os.geteuid()
            and path.stat().st_mode & 0o777 == 0o600 and path.stat().st_size < 16384, "manifest_invalid")
    manifest = json.loads(path.read_text())
    require(set(manifest) == set(ORIGINALS) and all(
        set(item) == {"image", "proof", "base"} and re.fullmatch(r"sha256:[a-f0-9]{64}", item["image"])
        and HEX.fullmatch(item["proof"]) and item["base"] == ORIGINALS[role][1]
        for role, item in manifest.items()), "manifest_contract_changed")
    return manifest


def main(support_sha):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(len(line) <= 16384 and line.endswith(b"\n") and not sys.stdin.buffer.read(1), "input_invalid")
        request = json.loads(line)
        validate_request(request, support_sha)
        approval = Approval(request)
        approval.validate()
        host = Host(approval, support_sha)
        with host.lock_host.lock():
            approval.check()
            ensure_root(STATE)
            operation = request["operation"]
            if operation == "prepare":
                require(not (STATE / (PRODUCT + ".json")).exists(), "manifest_already_prepared")
                manifest = host.prepare()
                path = STATE / (PRODUCT + ".json")
                with path.open("x") as handle:
                    json.dump(manifest, handle, sort_keys=True)
                    handle.flush()
                    os.fsync(handle.fileno())
                receipt = {"status": "prepared_verified", "product": PRODUCT,
                           "manifest_fingerprint": digest(manifest), "images": manifest}
            elif operation == "inventory":
                plan = host.collect(read_manifest())
                receipt = {"status": "inventory_verified", "inventory": plan, "fingerprint": digest(plan)}
            elif operation == "publish":
                for previous in STATE.glob("*.jsonl"):
                    require(ReleaseJournal(STATE, previous.stem).read()[-1]["event"] in
                            {"published_verified", "recovered_verified", "restoration_verified"},
                            "previous_attempt_unresolved")
                receipt = host.publish(read_manifest(), request["release"], ReleaseJournal(STATE, request["release"]))
            else:
                journal = ReleaseJournal(STATE, request["release"])
                if operation == "recovery-inventory":
                    proof = host.recovery_inventory(journal)
                    receipt = {"status": "recovery_inventory_verified", "recovery": proof, "fingerprint": digest(proof)}
                else:
                    receipt = host.recover(journal, request["approval"])
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except Exception as error:  # noqa: BLE001 -- nunca emitir configuração ou credenciais do host
        code = str(error) if isinstance(error, Refusal) else "facial_concurrency_0135_failed"
        print(json.dumps({"status": "refused", "error": code}))
        return 1
