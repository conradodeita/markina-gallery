"""Order the protected configuration cutover and retain the prior services."""

from typing import Protocol

from scripts.signup_operational_inventory import project_signup_release


class SignupCutoverError(RuntimeError):
    """Sanitized disposition for the operator."""


class SignupRuntime(Protocol):
    def guard(self) -> None: ...
    def inspect(self, *args) -> list[dict]: ...
    def assert_closed(self) -> None: ...
    def prepare_api(self, config: dict) -> None: ...
    def replace_worker(self, config: dict) -> None: ...
    def verify_retention(self) -> None: ...
    def switch_api(self) -> None: ...
    def verify_public(self) -> None: ...
    def restore_api(self) -> None: ...
    def restore_worker(self) -> None: ...
    def journal(self, event: str) -> None: ...


def apply_signup_config(runtime: SignupRuntime, fingerprint: str) -> None:
    runtime.guard()
    receipt, configs = project_signup_release(runtime.inspect)
    if receipt["fingerprint"] != fingerprint:
        raise SignupCutoverError("signup_cutover_inventory_changed")
    runtime.assert_closed()

    restore = []
    try:
        runtime.guard()
        runtime.journal("signup_prepare_api_intent")
        runtime.prepare_api(configs["api"])
        runtime.guard()
        runtime.assert_closed()
        runtime.journal("signup_replace_worker_intent")
        restore.append(runtime.restore_worker)
        runtime.replace_worker(configs["worker"])
        runtime.verify_retention()
        runtime.guard()
        runtime.assert_closed()
        runtime.journal("signup_switch_api_intent")
        restore.append(runtime.restore_api)
        runtime.switch_api()
        runtime.verify_public()
        runtime.assert_closed()
        runtime.journal("signup_cutover_verified_closed")
    except (Exception, KeyboardInterrupt):
        recovery_failed = False
        for revert in reversed(restore):
            try:
                revert()
            except (Exception, KeyboardInterrupt):
                recovery_failed = True
        if recovery_failed:
            raise SignupCutoverError("signup_cutover_recovery_required") from None
        if restore:
            try:
                runtime.verify_public()
                runtime.assert_closed()
                runtime.journal("signup_cutover_restored_closed")
            except (Exception, KeyboardInterrupt):
                raise SignupCutoverError("signup_cutover_recovery_required") from None
            raise SignupCutoverError("signup_cutover_rolled_back") from None
        raise SignupCutoverError("signup_cutover_refused") from None
