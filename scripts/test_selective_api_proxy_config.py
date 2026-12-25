import os
from pathlib import Path

import pytest

from scripts.selective_api_proxy_config import (
    ProxyConfigError,
    candidate_config,
    replace_config,
)


def test_candidate_config_changes_only_the_two_reviewed_upstreams():
    original = (Path(__file__).resolve().parents[1] / "docker/nginx/nginx.conf").read_bytes().replace(b"\r\n", b"\n")
    replacement = candidate_config(original)
    assert replacement.count(b"proxy_pass http://api-31b8396d:8000;") == 2
    assert replacement.replace(b"proxy_pass http://api-31b8396d:8000;", b"proxy_pass http://api:8000;") == original
    with pytest.raises(ProxyConfigError, match="proxy_config_unreviewed"):
        candidate_config(original + b"\n")


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="Oracle uses Linux file descriptor guards")
def test_file_bind_keeps_inode_and_rejects_drift(tmp_path):
    config = tmp_path.resolve() / "proxy.conf"
    config.write_bytes(b"original")
    inode = config.stat().st_ino
    replace_config(config, expected=b"original", replacement=b"candidate")
    assert config.stat().st_ino == inode
    assert config.read_bytes() == b"candidate"
    with pytest.raises(ProxyConfigError, match="proxy_config_drift"):
        replace_config(config, expected=b"original", replacement=b"rollback")
    assert config.read_bytes() == b"candidate"
    replace_config(config, expected=b"candidate", replacement=b"original")
    assert config.read_bytes() == b"original"
