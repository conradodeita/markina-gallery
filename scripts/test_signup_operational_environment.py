import pytest

from scripts.signup_operational_environment import signup_environment


@pytest.mark.parametrize(("role", "extra"), [
    ("worker", set()),
    ("api", {
        "PHOTOGRAPHER_SIGNUP_PRODUCTION_ENABLED=true",
        "PHOTOGRAPHER_SIGNUP_EMAIL_DELIVERY_ENABLED=true",
        "PHOTOGRAPHER_EMAIL_RECOVERY_PRODUCTION_ENABLED=true",
    }),
])
def test_signup_environment_limits_changes_to_the_approved_role(role, extra):
    preserved = ["APP_ENV=production", "PHOTOGRAPHER_SIGNUP_TURNSTILE_ENABLED=true", "OTHER=fixture=value"]
    updated = signup_environment(role, [*preserved, "PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED=false"])
    assert updated[:len(preserved)] == preserved
    assert set(updated[len(preserved):]) == extra | {"PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED=true"}
    assert signup_environment(role, updated) == updated


def test_signup_environment_refuses_ambiguous_baseline():
    with pytest.raises(ValueError, match="signup_flag_baseline_invalid"):
        signup_environment("worker", ["PHOTOGRAPHER_SIGNUP_RETENTION_ENABLED=false"] * 2)
    with pytest.raises(ValueError, match="signup_service_outside_scope"):
        signup_environment("backup-worker", [])
