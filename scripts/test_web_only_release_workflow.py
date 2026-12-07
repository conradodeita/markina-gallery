"""Production policy: manual entry, bounded permissions, protected host and valid Bash."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/production-web-only-release.yml"


def test_workflow_is_manual_main_only_and_protects_every_host_operation():
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert set(workflow["on"]) == {"workflow_dispatch"}
    assert workflow["permissions"] == {}
    assert workflow["concurrency"]["group"] == "global-postgresql-publication"
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    jobs = workflow["jobs"]
    assert "github.ref == 'refs/heads/main'" in jobs["verify"]["if"]
    assert jobs["build"]["runs-on"] == "ubuntu-24.04-arm"
    assert jobs["execute"]["environment"] == "production"
    for job in jobs.values():
        assert set(job["permissions"]) <= {"actions", "contents"}
        assert set(job["permissions"].values()) == {"read"}
        for step in job["steps"]:
            if step.get("uses") == "actions/checkout@v4":
                assert step["with"]["persist-credentials"] == "false"


@pytest.mark.skipif(not shutil.which("bash"), reason="Bash obrigatório no runner Linux")
def test_all_shell_steps_parse_without_execution():
    workflow = yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    for job in workflow["jobs"].values():
        for step in job["steps"]:
            if "run" in step:
                result = subprocess.run(["bash", "-n"], input=step["run"], text=True, capture_output=True, check=False)
                assert result.returncode == 0, result.stderr
