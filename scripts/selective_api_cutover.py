"""Order the isolated API handoff and its reversible public effects."""

from contextlib import AbstractContextManager
from typing import Protocol

from scripts.selective_api_stage import verify_stage_health, verify_stage_receipt
from scripts.selective_api_stage_models import API_ALIAS
from scripts.selective_api_webhook_cutover import WebhookCutoverError, migrate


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


class PreparedCutover:
    """Compose the staged receipt, managed edge and Evolution under the host guard."""

    def __init__(self, *, guard, journal, originals, fingerprint, inspect, edge,
                 webhook_transport, webhook_secrets, verify_public, verify_original):
        self.check_approval = guard
        self.record = journal.record
        self.verify_public = verify_public
        self.verify_original = verify_original
        self._journal = journal
        self._originals = originals
        self._fingerprint = fingerprint
        self._inspect = inspect
        self._edge = edge
        self._webhook_transport = webhook_transport
        self._webhook_secrets = webhook_secrets

    def stage(self):
        self.check_approval()
        self._candidates = verify_stage_receipt(
            self._journal, self._originals, fingerprint=self._fingerprint, inspect=self._inspect,
        )
        self._edge.prepare()
        return self._candidates[API_ALIAS]

    def verify_candidate(self, candidate):
        self.check_approval()
        if self._candidates[API_ALIAS] != candidate:
            raise PublicationError("api_candidate_identity_changed")
        verify_stage_health(self._candidates, fingerprint=self._fingerprint, inspect=self._inspect)

    def migrate_webhooks(self):
        return migrate(self._webhook_secrets, read=self._webhook_transport.read,
                       write=self._webhook_transport.write, guard=self.check_approval,
                       journal=self.record)

    def switch_public(self, candidate):
        self.check_approval()
        self._edge.switch()

    def restore_public(self):
        self._edge.restore()
