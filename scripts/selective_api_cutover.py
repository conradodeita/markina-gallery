"""Order the isolated API handoff and its reversible public effects."""

from contextlib import AbstractContextManager
from typing import Protocol

from scripts.selective_api_webhook_cutover import WebhookCutoverError


class PublicationError(RuntimeError):
    """Sanitized outcome for the protected job."""


class Cutover(Protocol):
    def check_approval(self) -> None: ...
    def stage(self) -> str: ...
    def verify_candidate(self, candidate: str) -> None: ...
    def migrate_webhooks(self) -> AbstractContextManager[None]: ...
    def switch_public(self, candidate: str) -> None: ...
    def verify_public(self, candidate: str) -> None: ...
    def restore_public(self) -> None: ...
    def verify_original(self) -> None: ...
    def record(self, event: str, detail: str) -> None: ...


def publish(runtime: Cutover) -> str:
    """Leave both API instances available for verification and rollback."""
    proxy_touched = False
    proxy_restored = False
    try:
        runtime.check_approval()
        candidate = runtime.stage()
        runtime.verify_candidate(candidate)
        with runtime.migrate_webhooks():
            try:
                runtime.check_approval()
                runtime.verify_candidate(candidate)
                runtime.record("api_proxy_switch_intent", candidate)
                proxy_touched = True
                runtime.switch_public(candidate)
                runtime.verify_public(candidate)
                runtime.record("api_public_verification_complete", candidate)
            except (Exception, KeyboardInterrupt):
                if proxy_touched:
                    runtime.restore_public()
                    runtime.verify_original()
                    proxy_restored = True
                raise
        return candidate
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 - sanitize failures and restore.
        if proxy_touched and not proxy_restored:
            try:
                runtime.restore_public()
                runtime.verify_original()
            except Exception:  # noqa: BLE001 - preserve both containers on uncertainty.
                raise PublicationError("api_proxy_recovery_required") from None
        if isinstance(error, WebhookCutoverError) and str(error) == "webhook_recovery_required":
            raise PublicationError("api_webhook_recovery_required") from None
        if proxy_touched:
            raise PublicationError("api_publication_rolled_back") from None
        raise PublicationError("api_publication_refused") from None
