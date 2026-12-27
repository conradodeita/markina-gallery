"""Bind the signup supervisor to the Oracle Docker lock and receipts."""

import json
from pathlib import Path

from scripts.login_photo_release_execute import ensure_root
from scripts.owner_wallet_release_docker import WalletDockerHost, create_container
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_oracle_edge import NPM_NAME
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import HTTP, status
from scripts.signup_operational_api import prepare_signup_api
from scripts.signup_operational_cutover import apply_signup_config
from scripts.signup_operational_inventory import project_signup_release
from scripts.signup_operational_probes import check_private_signup, check_retention_worker, prove_retention_worker
from scripts.signup_operational_proxy import SignupOracleRoute, signup_edge
from scripts.signup_operational_worker import SignupWorkerHandoff

STATE = Path("/var/lib/markina-gallery/deploy-state/signup-operational")
SIGNUP_CONFIG = "https://pickyourpic.com.br/api/auth/photographer-signup/config"


def inspect(*args):
    return json.loads(docker(*args))


def inspect_one(identity):
    item, = inspect("container", "inspect", identity)
    require(item["Id"] == identity, "signup_inspect_identity_changed")
    return item


class OracleSignupRuntime:
    def __init__(self, guard, journal, worker, route, private_check, retention_check):
        self.guard = guard
        self.inspect = inspect
        self.record = journal.record
        self.worker = worker
        self.route = route
        self.private_check = private_check
        self.retention_check = retention_check
        self.candidate = None

    def journal(self, event):
        self.record(event)

    def assert_closed(self):
        require(status(SIGNUP_CONFIG) == 404, "signup_public_closed_unverified")

    def prepare_api(self, config):
        self.candidate = prepare_signup_api(
            config, guard=self.guard, journal=self.record, inspect=inspect_one,
            create=create_container, docker=docker, verify_private=self.private_check,
        )

        self.route.prepare(self.candidate)

    def replace_worker(self, config):
        self.worker.replace(config)

    def verify_retention(self):
        self.guard()
        check_retention_worker(self.worker.candidate, guard=self.guard, inspect=inspect_one)
        self.retention_check(self.worker.candidate)

    def switch_api(self):
        self.route.switch(self.candidate)

    def verify_public(self):
        require(all(status(url) == expected for url, expected in HTTP.items()),
                "signup_public_contract_changed")

    def restore_api(self):
        self.route.restore()

    def restore_worker(self):
        self.worker.restore()


def apply_on_oracle(approval, fingerprint, *, npm_token, retention_source):
    """Bind the route locally and require retention evidence from the protected caller."""
    host = WalletDockerHost(approval, STATE)

    def guard():
        host._assert_locked()
        approval.check()

    def drain(identity):
        guard()
        docker("stop", "--timeout", "120", identity, timeout=135)
        state = inspect_one(identity)["State"]
        require(not state["Running"] and state["ExitCode"] in {0, 143}, "signup_worker_drain_unverified")

    with host.lock():
        guard()
        inventory, _ = project_signup_release(inspect)
        require(inventory["fingerprint"] == fingerprint, "signup_cutover_inventory_changed")
        require(status(SIGNUP_CONFIG) == 404, "signup_public_closed_unverified")
        ensure_root(STATE)
        journal = ReleaseJournal(STATE, fingerprint)
        worker = SignupWorkerHandoff(
            inventory["services"]["worker"]["id"], fingerprint, inspect=inspect_one, docker=docker,
            create=create_container, drain=drain, guard=guard, journal=journal.record,
        )
        npm, = inspect("container", "inspect", NPM_NAME)
        edge = signup_edge(npm["Id"], inspect=inspect, docker=docker, approval=guard,
                           journal=journal.record, token=npm_token)
        edge.prepare()
        journal.begin(inventory)
        route = SignupOracleRoute(
            inspect_one(inventory["services"]["proxy"]["id"]), STATE / f"{fingerprint}-proxy",
            fingerprint, edge=edge, guard=guard, journal=journal.record, docker=docker,
            create=create_container, inspect=inspect_one,
        )
        runtime = OracleSignupRuntime(
            guard, journal, worker, route, lambda identity: check_private_signup(identity, docker),
            lambda identity: prove_retention_worker(identity, retention_source, docker),
        )
        apply_signup_config(runtime, fingerprint)
