"""Bind candidate-specific evidence to the reversible cutover sequence."""

from scripts.automatic_subdomain_edge import candidate_edge_inputs
from scripts.automatic_subdomain_inventory import CANDIDATES, digest, require, snapshot
from scripts.first_access_publish_host import switch_routes, switch_worker_and_routes
from scripts.recovery_release_models import EDGE_FILES
from scripts.signup_operational_inventory import WORKER_NAME
from scripts.signup_operational_worker import SignupWorkerHandoff


def publish_candidate(
    fingerprint, *, worker_body, staged, inspect, docker, create, drain, guard,
    record, verify_worker, managed, read, write, check, verify, verify_restored,
):
    """Run under the publisher's approved host lock with verified staged services."""
    guard()
    inventory = snapshot()
    require(digest(inventory) == fingerprint, "automatic_subdomain_inventory_changed")
    for role in ("api", "web"):
        candidate = staged[role]
        item = inspect(candidate["id"])
        require(
            item["Id"] == candidate["id"] and item["Image"] == CANDIDATES[role]
            and item["State"]["Running"] and item["State"].get("Health", {}).get("Status") == "healthy"
            and not item["HostConfig"].get("PortBindings"),
            "automatic_subdomain_staged_service_changed",
        )
    files = {}
    for name in EDGE_FILES:
        source = read(name)
        files[name] = (source, candidate_edge_inputs(name, source))

    def change_routes():
        switch_routes(
            managed, files, read=read, write=write, check=check, verify=verify,
            verify_restored=verify_restored, record=record,
        )

    active = inventory["services"][WORKER_NAME]
    worker = SignupWorkerHandoff(
        active["id"], fingerprint, inspect=inspect, docker=docker, create=create, drain=drain,
        guard=guard, journal=record, original_image=active["image"],
        candidate_image=CANDIDATES["backup-worker"],
    )
    guard()
    require(snapshot() == inventory, "automatic_subdomain_inventory_changed")
    switch_worker_and_routes(
        worker, worker_body, verify_worker=lambda: verify_worker(worker.candidate),
        change_routes=change_routes,
    )
