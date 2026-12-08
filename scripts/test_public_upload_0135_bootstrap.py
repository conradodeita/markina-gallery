"""Exercise the same restricted import path as the remote bootstrap."""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts import global_postgresql_publication_caller as caller
from scripts.public_upload_0135_bootstrap import ALLOWED

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(sys.platform == "win32", reason="O carregador de produção roda em Linux.")
def test_pinned_loader_imports_upload_host(monkeypatch):
    def checkout_source(_command, _object_type, reference):
        return (ROOT / reference.split(":", 1)[1]).read_bytes()

    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    monkeypatch.setattr(caller, "MODULES", tuple(dict.fromkeys((*caller.MODULES, *ALLOWED))))
    with caller.pinned_scripts(revision, read=checkout_source):
        from scripts.public_upload_0135_host import main

        assert callable(main)
