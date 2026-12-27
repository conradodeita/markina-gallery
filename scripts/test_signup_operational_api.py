from scripts.selective_api_stage_models import API_NETWORK
from scripts.signup_operational_api import prepare_signup_api
from scripts.signup_operational_inventory import SERVICES, SIGNUP_API_ALIAS


def test_private_api_candidate_checks_health_and_signup_before_handoff():
    identity = "a" * 64
    image = SERVICES["api"][1]
    endpoint = {"NetworkID": "b" * 64, "Aliases": [SIGNUP_API_ALIAS]}
    body = {"Image": image, "Hostname": SIGNUP_API_ALIAS, "Env": ["APP_ENV=production"], "HostConfig": {},
            "NetworkingConfig": {"EndpointsConfig": {API_NETWORK: endpoint}}}
    events = []
    item = {
        "Id": identity, "Name": "/" + SIGNUP_API_ALIAS, "Image": image, "Config": {"Env": body["Env"]},
        "HostConfig": {}, "RestartCount": 0, "NetworkSettings": {"Networks": {API_NETWORK: endpoint}},
        "Mounts": [{"Destination": "/run/secrets/pyp-turnstile", "RW": False}],
        "State": {"Status": "created", "Running": False},
    }

    def docker(command, target):
        assert (command, target) == ("start", identity)
        item["State"] = {"Status": "running", "Running": True, "Health": {"Status": "healthy"}}

    assert prepare_signup_api(
        body, guard=lambda: None, journal=lambda event, _: events.append(event), inspect=lambda _: item,
        create=lambda _name, _body: identity, docker=docker,
        verify_private=lambda _: events.append("private_closed"),
    ) == identity
    assert events == ["signup_api_create_intent", "signup_api_candidate_identified", "signup_api_start_intent",
                      "private_closed", "signup_api_candidate_verified_closed"]
