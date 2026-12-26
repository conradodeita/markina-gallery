"""Run the prepared selective cutover under the Oracle production lock."""

from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_cutover import PreparedCutover, publish
from scripts.selective_api_oracle_edge import NPM_NAME, oracle_edge
from scripts.selective_api_oracle_stage import INVENTORY_SUPPORT_SHA, STATE, inspect
from scripts.selective_api_private_evolution import PrivateEvolutionTransport, expected_webhook_secrets
from scripts.selective_api_stage import verify_stage_health, verify_stage_receipt
from scripts.selective_api_stage_models import API_ALIAS, require
from scripts.selective_recovery_0138_inventory import HTTP, capture, inventory, status

WILDCARD_DENIAL = "https://saas-readiness-probe-20261108.pickyourpic.com.br/api/health"


def publish_on_oracle(approval, fingerprint, *, npm_token, webhook_source,
                      verify_ingress):
    """Called by the separately approved publication entry point."""
    host = WalletDockerHost(approval, STATE)

    def guard():
        host._assert_locked()
        approval.check()

    with host.lock():
        guard()
        before = capture(inspect)
        require(inventory(INVENTORY_SUPPORT_SHA, inspect)["fingerprint"] == fingerprint
                and capture(inspect) == before, "selective_publish_inventory_changed")

        journal = ReleaseJournal(STATE, fingerprint)
        edge_container, = inspect("container", "inspect", NPM_NAME)
        edge = oracle_edge(edge_container["Id"], inspect=inspect, docker=docker,
                           approval=guard, journal=journal.record, token=npm_token)

        def inspect_one(identity):
            item, = inspect("container", "inspect", identity)
            return item

        originals = (before[0]["container"], before[3]["container"])
        candidates = verify_stage_receipt(journal, originals, fingerprint=fingerprint, inspect=inspect_one)

        original_api = inspect_one(originals[0])
        candidate_api = inspect_one(candidates[API_ALIAS])
        require(original_api["Id"] == originals[0] and candidate_api["Id"] == candidates[API_ALIAS],
                "selective_webhook_executor_changed")
        webhook_secrets = expected_webhook_secrets(original_api, candidate_api)

        def check_webhook_executor(identity):
            guard()
            require(identity == candidates[API_ALIAS], "selective_webhook_executor_changed")
            verify_stage_health(candidates, fingerprint=fingerprint, inspect=inspect_one)

        webhook_transport = PrivateEvolutionTransport(
            candidates[API_ALIAS], source=webhook_source, guard=check_webhook_executor, docker=docker,
        )

        def check_ingress(candidate):
            guard()
            require(all(status(url) == expected for url, expected in {**HTTP, WILDCARD_DENIAL: 403}.items()),
                    "selective_publish_public_contract_changed")
            verify_ingress(candidate)
            require(capture(inspect) == before, "selective_publish_originals_changed")

        check_ingress(None)
        runtime = PreparedCutover(
            guard=guard, journal=journal, originals=originals,
            fingerprint=fingerprint, inspect=inspect_one, edge=edge, webhook_transport=webhook_transport,
            webhook_secrets=webhook_secrets, verify_public=check_ingress,
            verify_original=lambda: check_ingress(None),
        )
        return publish(runtime)
