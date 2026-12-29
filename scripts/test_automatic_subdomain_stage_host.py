from scripts import automatic_subdomain_stage_host as host
from scripts.automatic_subdomain_inventory import CANDIDATES, digest


def test_staging_binds_approved_candidate_and_own_inventory(monkeypatch):
    inventory = {"candidate_images": CANDIDATES}
    monkeypatch.setattr(host, "snapshot", lambda: inventory)

    def stage(approval, **options):
        assert approval == "approved"
        assert options["images"] == CANDIDATES
        assert options["aliases"] == (host.API_ALIAS, host.WEB_ALIAS, host.PROXY_ALIAS)
        assert options["inventory_reader"](None)["fingerprint"] == digest(inventory)
        assert options["state"] == host.STATE
        return "staged"

    monkeypatch.setattr(host, "stage", stage)
    assert host.stage_candidate("approved") == "staged"
