"""Render the signup proxy from the verified, currently published bundle."""

from scripts.selective_api_proxy_bundle import FILES, PROXY_ALIAS, digest
from scripts.selective_api_proxy_config import CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM, ORIGINAL_SHA256
from scripts.selective_api_stage_models import require
from scripts.signup_operational_inventory import SIGNUP_API_ALIAS

SIGNUP_PROXY_ALIAS = PROXY_ALIAS + "-signup"
WILDCARD_SOURCE_HASH = "23f311d1a680df716977f5fc107f87a953510a28a38af8f3b111b7230c510802"
SIGNUP_UPSTREAM = f"proxy_pass http://{SIGNUP_API_ALIAS}:8000;".encode()


def signup_proxy_inputs(source):
    require(set(source) == set(FILES), "signup_proxy_scope_changed")
    current = source["default.conf"]
    require(current.count(CANDIDATE_UPSTREAM) == 2
            and digest(current.replace(CANDIDATE_UPSTREAM, ORIGINAL_UPSTREAM)) == ORIGINAL_SHA256
            and all(digest(source[name]) == FILES[name] for name in ("nginx.conf", "mime.types")),
            "signup_proxy_source_changed")
    return {**source, "default.conf": current.replace(CANDIDATE_UPSTREAM, SIGNUP_UPSTREAM)}


def signup_wildcard(source):
    """Render only the reviewed wildcard routes for the new proxy."""
    original = f"proxy_pass http://{PROXY_ALIAS}:80".encode()
    candidate = f"proxy_pass http://{SIGNUP_PROXY_ALIAS}:80".encode()
    require(digest(source) == WILDCARD_SOURCE_HASH and source.count(original) == 2,
            "signup_wildcard_source_changed")
    return source.replace(original, candidate)


def signup_edge(identity, **kwargs):
    from scripts.selective_api_oracle_edge import oracle_edge

    return oracle_edge(identity, targets=(PROXY_ALIAS, SIGNUP_PROXY_ALIAS),
                       render=lambda _name, source: signup_wildcard(source), **kwargs)
