"""Render the signup proxy from the verified, currently published bundle."""

from scripts.selective_api_proxy_bundle import FILES, digest
from scripts.selective_api_proxy_config import CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM, ORIGINAL_SHA256
from scripts.selective_api_stage_models import require
from scripts.signup_operational_inventory import SIGNUP_API_ALIAS

SIGNUP_UPSTREAM = f"proxy_pass http://{SIGNUP_API_ALIAS}:8000;".encode()


def signup_proxy_inputs(source):
    require(set(source) == set(FILES), "signup_proxy_scope_changed")
    current = source["default.conf"]
    require(current.count(CANDIDATE_UPSTREAM) == 2
            and digest(current.replace(CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM)) == ORIGINAL_SHA256
            and all(digest(source[name]) == FILES[name] for name in ("nginx.conf", "mime.types")),
            "signup_proxy_source_changed")
    return {**source, "default.conf": current.replace(CANDIDATE_UPSTREAM, SIGNUP_UPSTREAM)}
