"""Run the prepared selective cutover under the Oracle production lock."""

from scripts.owner_wallet_release_docker import WalletDockerHost
from scripts.owner_wallet_release_journal import ReleaseJournal
from scripts.owner_wallet_release_stage import docker
from scripts.selective_api_cutover import PreparedCutover, publish
from scripts.selective_api_oracle_edge import NPM_NAME, oracle_edge
from scripts.selective_api_oracle_stage import INVENTORY_SUPPORT_SHA, STATE, inspect
from scripts.selective_api_stage_models import require
from scripts.selective_recovery_0138_inventory import HTTP, capture, inventory, status

WILDCARD_DENIAL = "https://wildcard-acceptance-20261223.pickyourpic.com.br/api/health"


def publish_on_oracle(approval, fingerprint, *, npm_token, webhook_transport, webhook_secrets,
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

        def check_ingress(candidate):
            guard()
            require(all(status(url) == expected for url, expected in {**HTTP, WILDCARD_DENIAL: 403}.items()),
                    "selective_publish_public_contract_changed")
            verify_ingress(candidate)
            require(capture(inspect) == before, "selective_publish_originals_changed")

        runtime = PreparedCutover(
            guard=guard, journal=journal, originals=(before[0]["container"], before[3]["container"]),
            fingerprint=fingerprint, inspect=inspect_one, edge=edge, webhook_transport=webhook_transport,
            webhook_secrets=webhook_secrets, verify_public=check_ingress,
            verify_original=lambda: check_ingress(None),
        )
        return publish(runtime)
