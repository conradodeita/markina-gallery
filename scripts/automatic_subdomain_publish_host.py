"""Publish the staged automatic-subdomain candidate under the protected host lock."""

import json
import os
import sys

from scripts.automatic_subdomain_inventory import CANDIDATES
from scripts.automatic_subdomain_publish import publish_candidate
from scripts.automatic_subdomain_stage_host import (
    STATE,
    AutomaticStageApproval,
    inventory_reader,
)
from scripts.automatic_subdomain_stage_models import (
    API_ALIAS,
    PROXY_ALIAS,
    WEB_ALIAS,
    candidate_proxy_inputs,
)
from scripts.credit_catalog_0137_approval import matches_run
from scripts.first_access_publish_host import NEGATIVE, staged_candidates, verify_routes
from scripts.first_access_stage_host import inspect, inspect_one, verify_public_open
from scripts.owner_wallet_release_docker import (
    WalletDockerHost,
    create_container,
    reload_existing_proxy,
)
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.recovery_release_models import PREVIOUS_PROXY
from scripts.selective_api_managed_proxy_host import (
    HOST_PATH,
    ManagedHostError,
    ManagedMarkinaHost,
    NpmHostTransport,
)
from scripts.selective_api_oracle_edge import NPM_DATA, NPM_IMAGE, NPM_NAME
from scripts.selective_api_proxy_config import replace_config
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import canonical_hash, status
from scripts.signup_operational_inventory import WORKER_NAME, signup_container_body
from scripts.signup_operational_probes import check_retention_worker

FINGERPRINT = "775036924b94fdecfaea56675198b93d9722b83667662459d5f8220ebd3c57b0"
STAGE_RUN = 52583597932
STAGE_SHA = "f544b98955c0eb09613d58ed6b523e7cc5cfe056"
WILDCARD = "https://teste-de-cadastro-pick-your-pic.pickyourpic.com.br"


class PublishApproval(AutomaticStageApproval):
    workflow = ".github/workflows/automatic-subdomain-publish.yml"
    operation = "publish"

    def run_title(self):
        return f"Automatic subdomain publish {self.selection['fingerprint']}"

    def validate(self):
        super().validate()
        require(self.selection["fingerprint"] == FINGERPRINT, "automatic_publish_stage_changed")
        run = self.get(f"/actions/runs/{STAGE_RUN}")
        require(
            matches_run(run, STAGE_SHA, AutomaticStageApproval.workflow, "completed",
                        f"Automatic subdomain stage {FINGERPRINT}") and run.get("conclusion") == "success",
            "automatic_publish_stage_unverified",
        )


def publish(approval, npm_token, *, report):
    host = WalletDockerHost(approval, STATE)
    with host.lock():
        approval.check()
        report("inventory")
        inventory = inventory_reader(inspect)
        require(inventory["fingerprint"] == FINGERPRINT, "automatic_publish_inventory_changed")
        report("staged_receipt")
        candidates = staged_candidates(
            inventory, FINGERPRINT, state=STATE, aliases=(API_ALIAS, WEB_ALIAS, PROXY_ALIAS),
            images=CANDIDATES, proxy_role=PREVIOUS_PROXY, build_proxy=candidate_proxy_inputs,
            event="recovery_staged_without_traffic",
        )
        edge_id = inventory["services"][NPM_NAME]["id"]
        worker_id = inventory["services"][WORKER_NAME]["id"]
        journal = ReleaseJournal(STATE, canonical_hash({"stage": FINGERPRINT, "run": approval.selection["run_id"]}))

        def guard():
            host._assert_locked()
            approval.check()
            edge = inspect_one(edge_id)
            require(edge["Name"] == "/" + NPM_NAME and edge["Image"] == NPM_IMAGE
                    and edge["State"]["Running"] and any(
                        mount["Destination"] == "/data" and mount["Source"] == str(NPM_DATA)
                        and mount["Type"] == "bind" and mount["RW"] for mount in edge["Mounts"]
                    ), "automatic_publish_edge_changed")

        def baseline():
            verify_public_open()
            require(status(NEGATIVE) == 403 and status(WILDCARD + "/api/health") == 200,
                    "automatic_publish_wildcard_changed")

        def read(name):
            guard()
            return docker("exec", edge_id, "cat", f"/data/nginx/{name}")

        def write(name, expected, replacement):
            guard()
            replace_config(NPM_DATA / "nginx" / name, expected=expected, replacement=replacement)

        def check(*, reload=False):
            guard()
            if reload:
                reload_existing_proxy(edge_id)
            else:
                docker("exec", edge_id, "nginx", "-t")

        def drain(identity):
            guard()
            docker("stop", "--timeout", "120", identity, timeout=135)
            state = inspect_one(identity)["State"]
            require(not state["Running"] and state["ExitCode"] in {0, 143}, "automatic_worker_drain_failed")

        def worker_health(identity):
            check_retention_worker(identity, guard=guard, inspect=inspect_one,
                                   expected_image=CANDIDATES["backup-worker"])

        report("public_baseline")
        guard()
        baseline()
        report("worker_configuration")
        body = signup_container_body("worker", inspect_one(worker_id))
        body["Image"] = CANDIDATES["backup-worker"]
        targets = (PREVIOUS_PROXY, PROXY_ALIAS)
        transport = NpmHostTransport(npm_token, targets=targets)
        managed = ManagedMarkinaHost(transport.get, transport.put, guard, journal.record, targets=targets)
        report("npm_readback")
        try:
            transport.get(HOST_PATH)
        except ManagedHostError as exc:
            if str(exc) == "npm_authentication_refused":
                report("npm_authentication_refused")
            raise
        report("journal")
        journal.begin({"inventory": inventory, "candidates": candidates})
        report("cutover")
        publish_candidate(
            FINGERPRINT, worker_body=body, staged={"api": {"id": candidates[API_ALIAS]},
                                                  "web": {"id": candidates[WEB_ALIAS]}},
            inspect=inspect_one, docker=docker, create=create_container, drain=drain, guard=guard,
            record=journal.record, verify_worker=worker_health, managed=managed,
            read=read, write=write, check=check, verify_restored=baseline,
            verify=lambda: verify_routes(candidates, api_alias=API_ALIAS, proxy_alias=PROXY_ALIAS, wildcard=WILDCARD),
        )


def main(support):
    phase = "authorization"

    def report(value):
        nonlocal phase
        phase = value

    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "automatic_publish_request_invalid")
        request = json.loads(line)
        npm_token = request.pop("npm_token")
        approval = PublishApproval(request, support)
        approval.validate()
        publish(approval, npm_token, report=report)
        print('{"status":"published_verified"}')
        return 0
    except Exception:  # noqa: BLE001 - suppress runtime configuration.
        print(json.dumps({"status": "refused_or_recovery_required", "error": "automatic_publish_failed",
                          "phase": phase}))
        return 1
