"""Guarded in-place update for the single read-only Nginx file bind."""

import hashlib
import os
import stat
from pathlib import Path

ORIGINAL_SHA256 = "0ab727b84f86e6a0d2b637ef7079ab1202296de4a53b9a6c9185a971a5be6c01"
ORIGINAL_UPSTREAM = b"proxy_pass http://api:8000;"
CANDIDATE_UPSTREAM = b"proxy_pass http://api-31b8396d:8000;"
MAX_BYTES = 65536


class ProxyConfigError(RuntimeError):
    pass


def candidate_config(original: bytes) -> bytes:
    if hashlib.sha256(original).hexdigest() != ORIGINAL_SHA256 or original.count(ORIGINAL_UPSTREAM) != 2:
        raise ProxyConfigError("proxy_config_unreviewed")
    return original.replace(ORIGINAL_UPSTREAM, CANDIDATE_UPSTREAM)


def replace_config(path: Path, *, expected: bytes, replacement: bytes) -> None:
    """Retain the inode mounted in Nginx and reject external modifications."""
    if path.resolve() != path:
        raise ProxyConfigError("proxy_config_path_unverified")
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "r+b", buffering=0) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
            raise ProxyConfigError("proxy_config_file_invalid")
        observed = stream.read(MAX_BYTES + 1)
        if observed != expected:
            raise ProxyConfigError("proxy_config_drift")
        stream.seek(0)
        try:
            if stream.write(replacement) != len(replacement):
                raise ProxyConfigError("proxy_config_short_write")
            stream.truncate()
            os.fsync(stream.fileno())
        except OSError as error:
            raise ProxyConfigError("proxy_config_write_unconfirmed") from error
        stream.seek(0)
        if stream.read(MAX_BYTES + 1) != replacement:
            raise ProxyConfigError("proxy_config_readback_invalid")
