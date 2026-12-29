import pytest

from scripts import recovery_release_models as baseline
from scripts.automatic_subdomain_edge import candidate_edge_inputs
from scripts.automatic_subdomain_stage_models import PROXY_ALIAS


@pytest.mark.parametrize("name", baseline.EDGE_FILES)
def test_edge_plan_changes_only_reviewed_destinations(name, monkeypatch):
    _, prefix, count = baseline.EDGE_FILES[name]
    old = f"{prefix}{baseline.PREVIOUS_PROXY}:80".encode()
    source = b"# unchanged\n" + b"\n".join([old] * count)
    monkeypatch.setitem(baseline.EDGE_FILES, name, (baseline.digest(source), prefix, count))
    assert candidate_edge_inputs(name, source) == source.replace(
        old, f"{prefix}{PROXY_ALIAS}:80".encode(),
    )
    with pytest.raises(RuntimeError, match="edge_source_changed"):
        candidate_edge_inputs(name, source + b"# drift")
