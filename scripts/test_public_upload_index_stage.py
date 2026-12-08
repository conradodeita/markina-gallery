from copy import deepcopy

import pytest

from scripts.public_upload_index_stage import ROLE, verify_candidate

VERIFY_EXAMPLE_REVISION = "1" * 40


def images():
    base = {
        "Os": "linux",
        "Architecture": "arm64",
        "Id": "sha256:" + "a" * 64,
        "RootFS": {"Layers": ["base"]},
        "Config": {"Labels": {"base": "true"}, "Entrypoint": ["python"], "Env": ["LANG=C"]},
    }
    candidate = deepcopy(base)
    candidate["Id"] = "sha256:" + "b" * 64
    candidate["RootFS"]["Layers"].append("overlay")
    candidate["Config"]["Labels"].update({
        "com.markina-gallery.build-target": ROLE,
        "org.opencontainers.image.revision": VERIFY_EXAMPLE_REVISION,
    })
    return base, candidate


def test_candidate_preserves_base_layers_and_process_config():
    base, candidate = images()
    verify_candidate(base, candidate, VERIFY_EXAMPLE_REVISION)


@pytest.mark.parametrize("mutation", ["layer", "command", "labels", "architecture"])
def test_candidate_rejects_runtime_or_provenance_drift(mutation):
    base, candidate = images()
    if mutation == "layer":
        candidate["RootFS"]["Layers"].insert(1, "unapproved")
    elif mutation == "command":
        candidate["Config"]["Entrypoint"] = ["/bin/sh"]
    elif mutation == "labels":
        candidate["Config"]["Labels"]["other"] = "true"
    else:
        candidate["Architecture"] = "amd64"
    with pytest.raises(ValueError, match="public_upload_index_"):
        verify_candidate(base, candidate, VERIFY_EXAMPLE_REVISION)
