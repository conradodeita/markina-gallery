"""Manual native prepare, read-only inventory and separately approved publication."""

import json
import os
import sys

from scripts.tenant_facial_photo_0136_approval import Approval, validate_request
from scripts.tenant_facial_photo_0136_artifacts import (
    build_native,
    prepared_images,
    validate_manifest,
)
from scripts.tenant_facial_photo_0136_contract import (
    PRODUCT,
    SHA,
    START,
    Refusal,
    digest,
    prepare_stage,
    require,
)
from scripts.tenant_facial_photo_0136_execute import publish, recover
from scripts.tenant_facial_photo_0136_runtime import STATE, Runtime


def manifest_path(support):
    require(isinstance(support, str) and SHA.fullmatch(support), "support_invalid")
    return STATE / f"{PRODUCT}-{support}.json"


def read_manifest(support, *, optional=False):
    from scripts.nginx_compose_provenance import private_directory, private_read

    path = manifest_path(support)
    try:
        private_directory(STATE)
        try:
            raw = private_read(path)
        except FileNotFoundError:
            # The legacy file is read-only and remains bound to its recorded support.
            legacy = validate_manifest(json.loads(private_read(STATE / (PRODUCT + ".json"))))
            if legacy["support"] == support:
                return legacy
        else:
            value = validate_manifest(json.loads(raw))
            require(value["support"] == support, "manifest_support_changed")
            return value
    except FileNotFoundError:
        pass
    require(optional, "manifest_missing")
    return None


def dispatch(request, runtime):
    from scripts.login_photo_release_execute import ensure_root
    from scripts.nginx_compose_provenance import private_write
    from scripts.owner_wallet_release_journal import ReleaseJournal
    from scripts.owner_wallet_release_stage import image

    operation = request["operation"]
    runtime.manifest = read_manifest(request["support_sha"], optional=operation in {"inventory", "prepare"})
    if operation == "inventory":
        plan, _, activity = runtime.collect(runtime.manifest)
        activity["prepared_images"] = prepared_images(runtime.run, request["support_sha"])
        activity["manifest_present"] = runtime.manifest is not None
        return {"status": "inventory_verified", "inventory": plan, "activity": activity, "fingerprint": digest(plan)}
    if operation == "prepare":
        require(runtime.manifest is None, "manifest_already_prepared")
        prepare_stage("inventory_before_build")
        plan, selected, activity = runtime.collect()
        require(plan["schema"] == START and digest(plan) == request["approval"], "prepare_inventory_changed")
        require(activity["disk_free_bytes"] >= 8 * 1024 ** 3, "prepare_disk_headroom_insufficient")
        prepare_stage("inventory_approved")
        manifest = build_native(runtime.run, image, selected, request["support_sha"])
        prepare_stage("inventory_after_build")
        runtime.revalidate(plan)
        prepare_stage("manifest_write")
        ensure_root(STATE)
        private_write(manifest_path(request["support_sha"]), json.dumps(manifest, sort_keys=True).encode())
        prepare_stage("completed")
        return {"status": "prepared_verified", "manifest": manifest, "manifest_fingerprint": digest(manifest)}
    require(runtime.manifest is not None, "manifest_missing")
    journal = ReleaseJournal(STATE, request["release"])
    if operation == "publish":
        if journal.path.exists():
            rows = journal.read()
            require(rows[-1]["event"] == "published_verified", "earlier_attempt_requires_recovery")
            proof, plan, candidates = runtime.recovery_inventory(journal)
            require(candidates == rows[-1]["detail"]["candidates"], "published_identity_changed")
            for identity in candidates.values():
                runtime.healthy(identity)
            runtime.assert_expanded()
            runtime.assert_peers(plan, candidates.values())
            from scripts.web_only_release_host import http_health

            http_health()
            return rows[-1]["detail"]
        return publish(runtime, runtime.manifest, request["approval"], journal)
    if operation == "recovery-inventory":
        proof, _, _ = runtime.recovery_inventory(journal)
        return {"status": "recovery_inventory_verified", "recovery": proof, "fingerprint": digest(proof)}
    return recover(runtime, journal, request["approval"])


def main(support):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(len(line) <= 16384 and line.endswith(b"\n") and not sys.stdin.buffer.read(1), "input_invalid")
        request = json.loads(line)
        validate_request(request, support)
        approval = Approval(request)
        approval.validate()
        runtime = Runtime(approval, support)
        with runtime.lock_host.lock():
            runtime.check()
            receipt = dispatch(request, runtime)
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except Exception as error:  # noqa: BLE001 - never print host details or credentials
        code = str(error) if isinstance(error, Refusal) else "tenant_facial_photo_0136_host_failed"
        print(json.dumps({"status": "refused", "error": code}))
        return 1
