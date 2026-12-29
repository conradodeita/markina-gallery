"""Private API, web and proxy models for the automatic-subdomain release."""

from scripts.automatic_subdomain_inventory import CANDIDATES, REVISION, SERVICES
from scripts.recovery_release_models import PREVIOUS_API, PREVIOUS_PROXY, PREVIOUS_WEB
from scripts.recovery_release_models import proxy_inputs as recovery_proxy_inputs
from scripts.selective_api_stage_models import API_NETWORK, EDGE_NETWORK, model, require

API_ALIAS = "api-automatic-subdomain-" + REVISION[:8]
WEB_ALIAS = "web-automatic-subdomain-" + REVISION[:8]
PROXY_ALIAS = "proxy-automatic-subdomain-" + REVISION[:8]


def candidate_proxy_inputs(source):
    # Reuse the previous release's exact baseline and upstream count checks.
    from scripts.recovery_release_models import API_ALIAS as RECOVERY_API
    from scripts.recovery_release_models import WEB_ALIAS as RECOVERY_WEB

    bundle = recovery_proxy_inputs(source)
    config = bundle["default.conf"]
    return {
        **bundle,
        "default.conf": config.replace(
            f"://{RECOVERY_API}:8000;".encode(), f"://{API_ALIAS}:8000;".encode(),
        ).replace(
            f"://{RECOVERY_WEB}:3000;".encode(), f"://{WEB_ALIAS}:3000;".encode(),
        ),
    }


def candidate_models(api, web, proxy, fingerprint):
    for name, item in ((PREVIOUS_API, api), (PREVIOUS_WEB, web), (PREVIOUS_PROXY, proxy)):
        require(
            item["Name"] == "/" + name and item["Image"] == SERVICES[name]
            and not item["HostConfig"].get("PortBindings"),
            "automatic_subdomain_baseline_changed",
        )
    require(
        any(mount["Destination"] == "/run/secrets/pyp-turnstile" and not mount["RW"]
            for mount in api["Mounts"]),
        "automatic_subdomain_turnstile_mount_missing",
    )
    return {
        "api": model(api, image=CANDIDATES["api"], alias=API_ALIAS, networks={API_NETWORK},
                     fingerprint=fingerprint),
        "web": model(web, image=CANDIDATES["web"], alias=WEB_ALIAS, networks={API_NETWORK},
                     fingerprint=fingerprint),
        "proxy": model(proxy, image=SERVICES[PREVIOUS_PROXY], alias=PROXY_ALIAS,
                       networks={API_NETWORK, EDGE_NETWORK}, fingerprint=fingerprint),
    }
