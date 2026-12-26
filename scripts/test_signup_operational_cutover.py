import pytest

from scripts.signup_operational_cutover import SignupCutoverError, apply_signup_config
from scripts.signup_operational_inventory import project_signup_release
from scripts.test_signup_operational_inventory import fixture_items


class Fixture:
    def __init__(self, fail=None):
        self.items = fixture_items()
        self.events = []
        self.fail = fail

    def inspect(self, *_args):
        return self.items

    def step(self, name):
        self.events.append(name)
        if self.fail == name:
            raise RuntimeError("synthetic failure")

    def guard(self): self.step("guard")
    def assert_closed(self): self.step("closed")
    def prepare_api(self, _config): self.step("prepare")
    def replace_worker(self, _config): self.step("replace_worker")
    def verify_retention(self): self.step("retention")
    def switch_api(self): self.step("switch_api")
    def verify_public(self): self.step("public")
    def restore_api(self): self.step("restore_api")
    def restore_worker(self): self.step("restore_worker")
    def journal(self, event): self.step(event)


def test_signup_cutover_leaves_signup_closed_and_checks_retention_before_switch():
    runtime = Fixture()
    fingerprint = project_signup_release(runtime.inspect)[0]["fingerprint"]
    apply_signup_config(runtime, fingerprint)
    assert runtime.events.index("retention") < runtime.events.index("switch_api")
    assert runtime.events[-2:] == ["closed", "signup_cutover_verified_closed"]


@pytest.mark.parametrize(("failure", "expected"), [
    ("replace_worker", ["restore_worker"]),
    ("retention", ["restore_worker"]),
    ("switch_api", ["restore_api", "restore_worker"]),
])
def test_signup_cutover_recovers_even_when_an_effect_returns_an_error(failure, expected):
    runtime = Fixture(failure)
    fingerprint = project_signup_release(runtime.inspect)[0]["fingerprint"]
    with pytest.raises(SignupCutoverError, match="signup_cutover_rolled_back"):
        apply_signup_config(runtime, fingerprint)
    assert [event for event in runtime.events if event.startswith("restore_")] == expected
    assert runtime.events[-3:] == ["public", "closed", "signup_cutover_restored_closed"]


def test_signup_cutover_refuses_mismatched_inventory_before_any_effect():
    runtime = Fixture()
    with pytest.raises(SignupCutoverError, match="signup_cutover_inventory_changed"):
        apply_signup_config(runtime, "unapproved")
    assert runtime.events == ["guard"]
