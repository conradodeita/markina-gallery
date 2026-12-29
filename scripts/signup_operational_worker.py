"""Guarded Docker name and lifecycle handoff for the general worker."""

import re

from scripts.selective_api_stage_models import require
from scripts.signup_operational_inventory import WORKER_IMAGE, WORKER_NAME

EXACT_ID = re.compile(r"[a-f0-9]{64}")


class SignupWorkerHandoff:
    def __init__(self, identity, fingerprint, *, inspect, docker, create, drain, guard, journal,
                 original_image=WORKER_IMAGE, candidate_image=WORKER_IMAGE):
        require(EXACT_ID.fullmatch(identity) and EXACT_ID.fullmatch(fingerprint), "signup_worker_scope_invalid")
        self.original = identity
        self.original_image = original_image
        self.candidate_image = candidate_image
        self.candidate = None
        self.pending = f"pyp-signup-worker-pending-{fingerprint[:12]}"
        self.retained = f"pyp-signup-worker-retained-{fingerprint[:12]}"
        self.inspect = inspect
        self.docker = docker
        self.create = create
        self.drain = drain
        self.guard = guard
        self.journal = journal

    def _state(self, identity, names):
        item = self.inspect(identity)
        expected_image = self.original_image if identity == self.original else self.candidate_image
        require(item["Id"] == identity and item["Image"] == expected_image
                and item["Name"] in {"/" + name for name in names}
                and not item["State"].get("Restarting") and not item["State"].get("Paused"),
                "signup_worker_identity_changed")
        return item["State"]

    def _effect(self, event, identity, action, *args):
        self.guard()
        self.journal(event, identity)
        return action(*args)

    def replace(self, body):
        require(body["Image"] == self.candidate_image, "signup_worker_image_changed")
        require(self._state(self.original, (WORKER_NAME,))["Running"], "signup_worker_original_stopped")
        candidate = self._effect("worker_create_intent", self.pending, self.create, self.pending, body)
        require(EXACT_ID.fullmatch(candidate) and candidate != self.original, "signup_worker_create_unverified")
        self.candidate = candidate
        self.journal("worker_candidate_identified", candidate)
        require(not self._state(candidate, (self.pending,))["Running"], "signup_worker_candidate_running")
        self._effect("worker_drain_intent", self.original, self.drain, self.original)
        require(not self._state(self.original, (WORKER_NAME,))["Running"], "signup_worker_drain_unverified")
        self._effect("worker_retain_intent", self.original, self.docker, "rename", self.original, self.retained)
        self._effect("worker_promote_intent", candidate, self.docker, "rename", candidate, WORKER_NAME)
        require(not self._state(self.original, (self.retained,))["Running"], "signup_worker_original_running")
        require(not self._state(candidate, (WORKER_NAME,))["Running"], "signup_worker_candidate_running")
        self._effect("worker_start_intent", candidate, self.docker, "start", candidate)

    def restore(self):
        candidate = self.candidate
        if candidate is not None:
            if self._state(candidate, (WORKER_NAME, self.pending))["Running"]:
                self._effect("worker_candidate_drain_intent", candidate, self.drain, candidate)
            require(not self._state(candidate, (WORKER_NAME, self.pending))["Running"],
                    "signup_worker_candidate_drain_unverified")
            if self.inspect(candidate)["Name"] == "/" + WORKER_NAME:
                self._effect("worker_candidate_retain_intent", candidate, self.docker, "rename", candidate, self.pending)

        self._state(self.original, (WORKER_NAME, self.retained))
        if self.inspect(self.original)["Name"] == "/" + self.retained:
            self._effect("worker_restore_name_intent", self.original, self.docker, "rename", self.original, WORKER_NAME)
        if not self._state(self.original, (WORKER_NAME,))["Running"]:
            self._effect("worker_restore_start_intent", self.original, self.docker, "start", self.original)
