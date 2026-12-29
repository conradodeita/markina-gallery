"""Private candidate probes for the signup operational release."""

import time

from scripts.selective_api_stage_models import require
from scripts.signup_operational_environment import WORKER_FLAGS
from scripts.signup_operational_inventory import WORKER_IMAGE, WORKER_NAME


def check_private_signup(identity, docker):
    for path, expected in (("/health", b"200"), ("/auth/photographer-signup/config", b"404")):
        observed = docker(
            "exec", identity, "curl", "--silent", "--show-error", "--noproxy", "*",
            "--max-time", "8", "--output", "/dev/null", "--write-out", "%{http_code}",
            "--header", "Host: pickyourpic.com.br", "--header", "X-Forwarded-Proto: https",
            "http://127.0.0.1:8000" + path, timeout=12,
        )
        require(observed == expected, "signup_private_http_contract_changed")


def check_retention_worker(identity, *, guard, inspect, timeout=90, expected_image=WORKER_IMAGE):
    deadline = time.monotonic() + timeout
    while True:
        guard()
        item = inspect(identity)
        state = item["State"]
        require(item["Id"] == identity and item["Name"] == "/" + WORKER_NAME
                and item["Image"] == expected_image and state["Running"]
                and not state.get("Restarting") and item["RestartCount"] == 0,
                "signup_retention_worker_changed")
        env = item["Config"]["Env"]
        require(all(env.count(f"{flag}=true") == 1 for flag in WORKER_FLAGS),
                "signup_retention_flag_unverified")
        if state.get("Health", {}).get("Status") == "healthy":
            return
        require(time.monotonic() < deadline, "signup_retention_worker_health_timeout")
        time.sleep(1)


def prove_retention_worker(identity, source, docker):
    require(isinstance(source, bytes) and 0 < len(source) <= 8192, "signup_retention_fixture_invalid")
    result = docker("exec", "-i", "--env", "DATABASE_URL=sqlite:///:memory:",
                    identity, "python", "-B", "-", data=source, timeout=30)
    require(result.strip() == b"signup_retention_synthetic_verified", "signup_retention_proof_failed")
