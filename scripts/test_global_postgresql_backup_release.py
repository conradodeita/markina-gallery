from __future__ import annotations

import hashlib
import json
import re
import subprocess
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from scripts import global_postgresql_backup_release as release
from scripts.global_postgresql_backup_release import (
    BUNDLE_TARGETS,
    CONTROL_PATHS,
    ReleaseGateError,
    ReleaseScopeError,
    create_release_bundle,
    create_release_bundle_manifest,
    create_release_manifest,
    load_b1_allowlist,
    load_b1_base_sha,
    main,
    parse_capacity_receipt,
    render_release_manifest_review_summary,
    validate_source_context,
    verify_built_image,
    verify_imported_bundle_images,
    verify_release_bundle,
    verify_release_bundle_manifest,
    verify_release_manifest,
)

SHA = "a" * 40
FINGERPRINT = "b" * 64


def test_validate_source_context_requires_main_reachable_sha_and_green_ci(tmp_path: Path) -> None:
    root, _, target = repository(tmp_path)
    git(root, "update-ref", "refs/heads/main", target)
    validate_source_context(
        root=root, ref="refs/heads/main", source_sha=target, run_sha=target,
        ci_sha=target, ci_conclusion="success",
    )

    invalid = [
        ("refs/heads/feature", target, target, target, "success", "ref_not_main"),
        ("refs/heads/main", "x" * 40, target, target, "success", "sha_invalid"),
        ("refs/heads/main", target, "c" * 40, target, "success", "source_sha_mismatch"),
        ("refs/heads/main", target, target, "c" * 40, "success", "ci_sha_mismatch"),
        ("refs/heads/main", target, target, target, "failure", "ci_not_green"),
    ]
    for ref, source, run, ci, conclusion, reason in invalid:
        with pytest.raises(ReleaseGateError, match=reason):
            validate_source_context(
                root=root, ref=ref, source_sha=source, run_sha=run,
                ci_sha=ci, ci_conclusion=conclusion,
            )


def test_validate_source_context_rejects_sha_outside_main_reachability(tmp_path: Path) -> None:
    root, _, target = repository(tmp_path)
    git(root, "update-ref", "refs/heads/main", target)
    git(root, "checkout", "--orphan", "off-main")
    git(root, "rm", "--cached", "-r", ".")
    (root / "off-main.txt").write_text("synthetic orphan\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "synthetic unreachable candidate")
    unreachable = git(root, "rev-parse", "HEAD")

    with pytest.raises(ReleaseGateError, match="not_reachable_from_main"):
        validate_source_context(
            root=root, ref="refs/heads/main", source_sha=unreachable,
            run_sha=unreachable, ci_sha=unreachable, ci_conclusion="success",
        )


def receipt(**overrides: str) -> str:
    values = {
        "backup_capacity_inventory": "complete",
        "backup_capacity_sha": SHA,
        "backup_capacity_fingerprint": FINGERPRINT,
        "backup_capacity_assessment": "review_required",
    }
    values.update(overrides)
    return "\n".join(f"{name}={value}" for name, value in values.items())


def test_capacity_receipt_binds_complete_snapshot_to_candidate_sha_and_approval() -> None:
    parsed = parse_capacity_receipt(
        receipt(), expected_sha=SHA, requested_fingerprint=FINGERPRINT,
    )

    assert parsed.support_sha == SHA
    assert parsed.fingerprint == FINGERPRINT
    assert parsed.completeness == "complete"


@pytest.mark.parametrize(
    ("text", "expected_sha", "fingerprint", "error"),
    [
        ("", SHA, FINGERPRINT, "field_missing_or_ambiguous"),
        (receipt(backup_capacity_inventory="partial"), SHA, FINGERPRINT, "incomplete"),
        (receipt(backup_capacity_sha="c" * 40), SHA, FINGERPRINT, "sha_mismatch"),
        (receipt(), "x" * 40, FINGERPRINT, "release_sha_invalid"),
        (receipt(), SHA, "x" * 64, "capacity_fingerprint_invalid"),
        (receipt(backup_capacity_fingerprint="c" * 64), SHA, FINGERPRINT, "fingerprint_mismatch"),
        (receipt(backup_capacity_assessment="approved"), SHA, FINGERPRINT, "assessment_invalid"),
    ],
)
def test_capacity_receipt_refuses_missing_partial_or_divergent_evidence(
    text: str, expected_sha: str, fingerprint: str, error: str,
) -> None:
    with pytest.raises(ReleaseGateError, match=error):
        parse_capacity_receipt(
            text, expected_sha=expected_sha, requested_fingerprint=fingerprint,
        )


def test_capacity_receipt_refuses_duplicate_security_fields() -> None:
    with pytest.raises(ReleaseGateError, match="ambiguous"):
        parse_capacity_receipt(
            receipt() + f"\nbackup_capacity_sha={SHA}",
            expected_sha=SHA,
            requested_fingerprint=FINGERPRINT,
        )


def test_capacity_receipt_refuses_unrecognized_lines() -> None:
    with pytest.raises(ReleaseGateError, match="field_missing_or_ambiguous"):
        parse_capacity_receipt(
            receipt() + "\nraw_capacity_field=not-allowed",
            expected_sha=SHA, requested_fingerprint=FINGERPRINT,
        )


@pytest.mark.parametrize("missing_field", ["backup_capacity_sha", "backup_capacity_fingerprint"])
def test_capacity_receipt_refuses_missing_candidate_binding_fields(missing_field: str) -> None:
    text = "\n".join(
        line for line in receipt().splitlines()
        if not line.startswith(f"{missing_field}=")
    )

    with pytest.raises(ReleaseGateError, match="field_missing_or_ambiguous"):
        parse_capacity_receipt(
            text, expected_sha=SHA, requested_fingerprint=FINGERPRINT,
        )


def release_bundle(tmp_path: Path, archive: bytes = b"synthetic image archive") -> tuple[Path, dict[str, object]]:
    archive_path = tmp_path / "images.tar.gz"
    archive_path.write_bytes(archive)
    manifest = create_release_bundle_manifest(
        target_sha=SHA,
        run_id=9,
        source_manifest_sha256="c" * 64,
        image_ids={target: f"sha256:{index:064x}" for index, target in enumerate(BUNDLE_TARGETS, 1)},
        image_archive=archive_path,
    )
    return archive_path, manifest


def test_release_bundle_binds_four_image_ids_to_same_run_sha_and_archive(tmp_path: Path) -> None:
    archive, manifest = release_bundle(tmp_path)

    receipt = verify_release_bundle_manifest(
        manifest, image_archive=archive, expected_sha=SHA, run_id=9,
        source_manifest_sha256="c" * 64,
    )

    assert receipt.target_sha == SHA
    assert receipt.run_id == 9
    assert {target for target, _ in receipt.image_ids} == set(BUNDLE_TARGETS)
    assert len(receipt.archive_sha256) == 64


@pytest.mark.parametrize(
    ("expected_sha", "run_id"),
    [("c" * 40, 9), (SHA, 10), (SHA, True)],
)
def test_release_bundle_rejects_sha_or_run_mismatch(
    expected_sha: str, run_id: int, tmp_path: Path,
) -> None:
    archive, manifest = release_bundle(tmp_path)

    with pytest.raises(ReleaseScopeError, match="bundle_identity_invalid"):
        verify_release_bundle_manifest(
            manifest, image_archive=archive,
            expected_sha=expected_sha, run_id=run_id,
            source_manifest_sha256="c" * 64,
        )


@pytest.mark.parametrize("change", ["missing", "extra", "invalid_digest"])
def test_release_bundle_rejects_incomplete_or_untrusted_image_targets(
    change: str, tmp_path: Path,
) -> None:
    image_ids = {
        target: f"sha256:{index:064x}" for index, target in enumerate(BUNDLE_TARGETS, 1)
    }
    if change == "missing":
        image_ids.pop("migrate")
    elif change == "extra":
        image_ids["api-runtime"] = f"sha256:{'e' * 64}"
    else:
        image_ids["web"] = "mutable:latest"
    archive = tmp_path / "images.tar.gz"
    archive.write_bytes(b"synthetic image archive")

    with pytest.raises(ReleaseScopeError, match="bundle_(identity|image_id)_invalid"):
        create_release_bundle_manifest(
            target_sha=SHA, run_id=9, source_manifest_sha256="c" * 64,
            image_ids=image_ids, image_archive=archive,
        )


def test_release_bundle_rejects_archive_tampering_or_size_mismatch(tmp_path: Path) -> None:
    archive, manifest = release_bundle(tmp_path)
    archive.write_bytes(b"synthetic image archive changed")

    with pytest.raises(ReleaseScopeError, match="bundle_archive_mismatch"):
        verify_release_bundle_manifest(
            manifest, image_archive=archive, expected_sha=SHA, run_id=9,
            source_manifest_sha256="c" * 64,
        )

    archive.write_bytes(b"synthetic image archive")
    manifest["image_archive_size"] = len(b"synthetic image archive") - 1
    with pytest.raises(ReleaseScopeError, match="bundle_archive_mismatch"):
        verify_release_bundle_manifest(
            manifest, image_archive=archive, expected_sha=SHA, run_id=9,
            source_manifest_sha256="c" * 64,
        )


def test_release_bundle_package_binds_manifest_and_images_under_one_sha256(tmp_path: Path) -> None:
    archive = tmp_path / "images.tar.gz"
    archive.write_bytes(b"synthetic image archive")
    output = tmp_path / "global-backup.bundle"
    image_ids = {target: f"sha256:{index:064x}" for index, target in enumerate(BUNDLE_TARGETS, 1)}

    digest = create_release_bundle(
        image_archive=archive, output=output, target_sha=SHA, run_id=9,
        source_manifest_sha256="c" * 64, image_ids=image_ids,
    )
    receipt = verify_release_bundle(
        output, expected_sha=SHA, run_id=9,
        source_manifest_sha256="c" * 64, expected_bundle_sha256=digest,
    )

    assert receipt.bundle_sha256 == digest
    assert receipt.archive_sha256 == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert {target for target, _ in receipt.image_ids} == set(BUNDLE_TARGETS)


def test_release_bundle_package_refuses_existing_output_and_tampering(tmp_path: Path) -> None:
    archive = tmp_path / "images.tar.gz"
    archive.write_bytes(b"synthetic image archive")
    output = tmp_path / "global-backup.bundle"
    output.write_bytes(b"preexisting")
    image_ids = {target: f"sha256:{index:064x}" for index, target in enumerate(BUNDLE_TARGETS, 1)}

    with pytest.raises(ReleaseScopeError, match="bundle_output_not_new"):
        create_release_bundle(
            image_archive=archive, output=output, target_sha=SHA, run_id=9,
            source_manifest_sha256="c" * 64, image_ids=image_ids,
        )
    assert output.read_bytes() == b"preexisting"

    output.write_bytes(b"tampered")
    with pytest.raises(ReleaseScopeError, match="bundle_digest_mismatch"):
        verify_release_bundle(
            output, expected_sha=SHA, run_id=9,
            source_manifest_sha256="c" * 64, expected_bundle_sha256="d" * 64,
        )


def test_bundle_cli_creates_and_verifies_exact_digest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    archive = tmp_path / "images.tar.gz"
    archive.write_bytes(b"synthetic image archive")
    output = tmp_path / "global-backup.bundle"
    image_ids = {
        target: f"sha256:{index:064x}" for index, target in enumerate(BUNDLE_TARGETS, 1)
    }
    create_args = [
        "create-bundle", "--images-archive", str(archive), "--output", str(output),
        "--target-sha", SHA, "--run-id", "9", "--source-manifest-sha256", "c" * 64,
    ]
    for target, image_id in image_ids.items():
        create_args.extend([f"--{target}-image-id", image_id])

    assert main(create_args) == 0
    created = capsys.readouterr().out
    digest = next(line.partition("=")[2] for line in created.splitlines()
                  if line.startswith("global_backup_bundle_sha256="))
    assert len(digest) == 64
    assert main([
        "verify-bundle", "--bundle", str(output), "--bundle-sha256", digest,
        "--target-sha", SHA, "--run-id", "9", "--source-manifest-sha256", "c" * 64,
    ]) == 0
    verified = capsys.readouterr().out.splitlines()
    assert "global_backup_bundle_targets=4" in verified
    assert {line for line in verified if line.startswith("image_")} == {
        f"image_{target}={image_id}" for target, image_id in image_ids.items()
    }


def test_b1_base_sha_comes_from_one_validated_table_row(tmp_path: Path) -> None:
    allowlist = tmp_path / "path-allowlists.md"
    allowlist.write_text(
        "| Unidade | Ref | Base | SHA de origem | Paths |\n"
        "| B1: #443 backup global | `origin/b1` | `" + "a" * 40 + "` | `" + "b" * 40 + "` | 64 |\n",
        encoding="utf-8",
    )

    assert load_b1_base_sha(allowlist) == "a" * 40
    allowlist.write_text(allowlist.read_text(encoding="utf-8") + allowlist.read_text(encoding="utf-8").splitlines()[-1] + "\n", encoding="utf-8")
    with pytest.raises(ReleaseScopeError, match="allowlist_base_invalid"):
        load_b1_base_sha(allowlist)


def test_b1_workflow_is_manual_scoped_and_has_no_mutating_executor() -> None:
    workflow = Path(__file__).resolve().parents[1] / ".github/workflows/global-postgresql-backup-release.yml"
    text = workflow.read_text(encoding="utf-8")

    assert "on:\n  workflow_dispatch:" in text
    assert "  push:" not in text and "  schedule:" not in text
    assert "GITHUB_REF" in text and "refs/heads/main" in text
    assert "scripts/verify_main_ci_evidence.py --sha" in text
    assert "global_postgresql_backup_release.py validate-source" in text
    assert "create-manifest" in text and "review-manifest" in text
    assert "verify-capacity" in text
    assert "create-bundle" in text and "verify-bundle" in text
    assert "actions/upload-artifact@v4" in text
    review_job = re.search(
        r"(?ms)^  review-ready:\n(?P<job>.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)", text,
    )
    build_job = re.search(
        r"(?ms)^  build-bundle:\n(?P<job>.*?)(?=^  [a-z][a-z0-9-]*:\n|\Z)", text,
    )
    assert review_job is not None
    assert build_job is not None
    assert re.search(
        r"(?m)^    needs: \[validate-source, build-bundle, review-inventory\]$",
        review_job.group("job"),
    )
    approval_job = text.split("\n  release-approval:\n")[1]
    assert "environment:" not in review_job.group("job")
    assert re.search(r"(?m)^    needs: review-ready$", approval_job)
    assert re.search(r"(?m)^    environment: global-backup-release$", approval_job)
    assert '"$bundle_result"' in review_job.group("job")
    assert "20261113_0126 → 20261127_0127 → 20261128_0128 → 20261128_0129 → 20261130_0130 → 20261130_0131 → 20261130_0132 → 20261201_0133" in review_job.group("job")
    assert '["run_id"]' in text and '["run_attempt"]' in text
    assert '[[ "$ci_run_id" =~ ^[1-9][0-9]*$ && "$ci_run_attempt" =~ ^[1-9][0-9]*$ ]]' in text
    assert "--ci-run-id" in text and "--ci-run-attempt" in text
    assert "ci_run_id: ${{ steps.source.outputs.ci_run_id }}" in text
    assert "ci_run_attempt: ${{ steps.source.outputs.ci_run_attempt }}" in text
    assert "CI_RUN_ID: ${{ needs.validate-source.outputs.ci_run_id }}" in review_job.group("job")
    assert "CI_RUN_ATTEMPT: ${{ needs.validate-source.outputs.ci_run_attempt }}" in review_job.group("job")
    for job in (build_job.group("job"), review_job.group("job")):
        assert '--ci-run-id "$CI_RUN_ID" --ci-run-attempt "$CI_RUN_ATTEMPT"' in job
    assert "b1_run_id=%s\\nci_run_id=%s\\nci_run_attempt=%s" in review_job.group("job")
    assert "capacity_fingerprint=%s\\nbundle_sha256=%s" in review_job.group("job")
    summary_append = "printf '%s\\n' \"$manifest_result\""
    assert summary_append in review_job.group("job")
    assert review_job.group("job").index("verify-bundle") < review_job.group("job").index(summary_append)
    assert "nenhuma migration ou publicação foi executada" in text
    for forbidden in ("ssh ", "DATABASE_URL", "PRODUCTION_SSH", "alembic downgrade", "docker compose"):
        assert forbidden not in text
    assert "apply-schema:" not in text
    assert "publish-compatible-services:" not in text


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True,
    ).stdout.strip()


def repository(tmp_path: Path) -> tuple[Path, str, str]:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "synthetic@example.invalid")
    git(root, "config", "user.name", "Synthetic Fixture")
    path = root / "allowed.txt"
    path.write_text("base\n", encoding="utf-8")
    git(root, "add", "allowed.txt")
    git(root, "commit", "-qm", "synthetic base")
    base = git(root, "rev-parse", "HEAD")
    path.write_text("candidate\n", encoding="utf-8")
    git(root, "commit", "-qam", "synthetic candidate")
    target = git(root, "rev-parse", "HEAD")
    return root, base, target


def test_b1_allowlist_reads_only_exact_entries_inside_its_section(tmp_path: Path) -> None:
    allowlist = tmp_path / "path-allowlists.md"
    allowlist.write_text(
        "## W1 — API/web\n- `outside-before.py`\n"
        "## B1 — backup global\n- `allowed.py`\n- `nested/helper.py`\n"
        "## Paths compartilhados resolvidos\n- `outside-after.py`\n",
        encoding="utf-8",
    )

    assert load_b1_allowlist(allowlist) == frozenset({
        "allowed.py", "nested/helper.py",
    }) | CONTROL_PATHS


def test_coordinated_b1_scope_accepts_approved_components_and_rejects_extra_file(tmp_path: Path) -> None:
    """A autorização conjunta continua exata; não autoriza outro módulo."""
    allowlist = Path(__file__).resolve().parents[1] / "openspec/changes/add-protected-global-postgresql-backup-release/path-allowlists.md"
    allowed = load_b1_allowlist(allowlist)
    assert load_b1_base_sha(allowlist) == "ad2e7ec171657862b6293be5260c912c47a5c815"
    root, _, base = repository(tmp_path)
    components = (
        "backend/app/media.py",  # hotfix upload
        "backend/app/owner_wallet_conversion.py",
        "backend/app/rclone_media_archive_storage.py",
        "backend/migrations/versions/20261201_0133_media_archive_provider_binding.py",
        "frontend/app/admin/payments/page.tsx",  # hotfix financeiro
        "frontend/app/admin/platform/page.tsx",
        "scripts/global_postgresql_maintenance_executor.py",  # manutenção B1 restrita
        "scripts/global_postgresql_host_drain.py",  # drenagem B1 com journal
        "scripts/global_postgresql_publication_models.py",  # candidatos B1 sem deploy implícito
    )
    for name in components:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("synthetic coordinated component\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "synthetic coordinated scope")
    target = git(root, "rev-parse", "HEAD")
    manifest = create_release_manifest(root, base_sha=base, target_sha=target,
                                       run_id=7, ci_run_id=70, ci_run_attempt=1, allowed_paths=allowed)
    assert {entry["path"] for entry in manifest["paths"]} == set(components)
    verify_release_manifest(root, manifest, target_sha=target, run_id=7,
                            ci_run_id=70, ci_run_attempt=1, allowed_paths=allowed)
    manifest["paths"][0]["git_blob"] = "f" * 40
    with pytest.raises(ReleaseScopeError, match="blob_mismatch"):
        verify_release_manifest(root, manifest, target_sha=target, run_id=7,
                                ci_run_id=70, ci_run_attempt=1, allowed_paths=allowed)
    extra = "backend/app/unapproved_scope_expansion.py"
    (root / extra).write_text("synthetic unapproved file\n", encoding="utf-8")
    git(root, "add", extra)
    git(root, "commit", "-qm", "synthetic rejected expansion")
    with pytest.raises(ReleaseScopeError, match="outside_allowlist"):
        create_release_manifest(root, base_sha=base, target_sha=git(root, "rev-parse", "HEAD"),
                                run_id=7, ci_run_id=70, ci_run_attempt=1, allowed_paths=allowed)


def test_release_manifest_binds_exact_paths_blobs_sha_and_run(tmp_path: Path) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=7,
        ci_run_id=70, ci_run_attempt=2,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    assert manifest["ci_run_id"] == 70
    assert manifest["ci_run_attempt"] == 2

    digest = verify_release_manifest(
        root, manifest, target_sha=target, run_id=7,
        ci_run_id=70, ci_run_attempt=2,
        allowed_paths=frozenset({"allowed.txt"}),
    )

    assert len(digest) == 64
    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=8,
            ci_run_id=70, ci_run_attempt=2,
            allowed_paths=frozenset({"allowed.txt"}),
        )


def test_manifest_cli_digest_matches_artifact_bytes_and_next_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    root, base, target = repository(tmp_path)
    monkeypatch.setattr(release, "__file__", str(root / "scripts/release.py"))
    allowlist = tmp_path / "allowlist.md"
    allowlist.write_text(
        "## B1 — backup global\n- `allowed.txt`\n## Paths compartilhados resolvidos\n", encoding="utf-8",
    )
    artifact = tmp_path / "release-manifest.json"
    context = ["--target-sha", target, "--run-id", "7", "--ci-run-id", "70",
               "--ci-run-attempt", "2", "--allowlist", str(allowlist)]
    assert main(["create-manifest", "--base-sha", base, "--output", str(artifact), *context]) == 0
    created = capsys.readouterr().out.splitlines()[0]
    assert created == "release_manifest_sha256=" + hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert main(["verify-manifest", "--manifest", str(artifact), *context]) == 0
    assert capsys.readouterr().out.strip() == created


def test_review_manifest_summary_lists_only_verified_paths_and_blobs(tmp_path: Path) -> None:
    root, base, target = repository(tmp_path)
    special_path = root / "allowed&name.txt"
    special_path.write_text("candidate\n", encoding="utf-8")
    git(root, "add", "allowed&name.txt")
    git(root, "commit", "-qm", "synthetic second candidate path")
    target = git(root, "rev-parse", "HEAD")
    allowed = frozenset({"allowed.txt", "allowed&name.txt"})
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=7,
        ci_run_id=70, ci_run_attempt=2, allowed_paths=allowed,
    )

    summary = render_release_manifest_review_summary(
        root, manifest, target_sha=target, run_id=7,
        ci_run_id=70, ci_run_attempt=2, allowed_paths=allowed,
    )

    expected_blob = git(root, "rev-parse", f"{target}:allowed&name.txt")
    assert "release_manifest_sha256=" in summary
    assert "### Paths e blobs Git do manifesto B1 verificado" in summary
    assert "allowed&amp;name.txt" in summary
    assert expected_blob in summary

    manifest["paths"][0]["git_blob"] = "f" * 40
    with pytest.raises(ReleaseScopeError, match="blob_mismatch"):
        render_release_manifest_review_summary(
            root, manifest, target_sha=target, run_id=7,
            ci_run_id=70, ci_run_attempt=2, allowed_paths=allowed,
        )


@pytest.mark.parametrize("invalid_run_id", [True, 1.0])
def test_release_manifest_rejects_non_integer_run_id(tmp_path: Path, invalid_run_id: object) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=1,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    manifest["run_id"] = invalid_run_id

    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=1,
            allowed_paths=frozenset({"allowed.txt"}),
        )


def test_release_manifest_refuses_extra_path_and_blob_tampering(tmp_path: Path) -> None:
    root, base, target = repository(tmp_path)
    with pytest.raises(ReleaseScopeError, match="outside_allowlist"):
        create_release_manifest(
            root, base_sha=base, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=1,
            allowed_paths=frozenset(),
        )

    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=1,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    manifest["paths"][0]["git_blob"] = "f" * 40
    with pytest.raises(ReleaseScopeError, match="blob_mismatch"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=1,
            allowed_paths=frozenset({"allowed.txt"}),
        )


@pytest.mark.parametrize("manifest", [None, [], "not-an-object"])
def test_release_manifest_refuses_non_object_json_roots(tmp_path: Path, manifest: object) -> None:
    root, _, target = repository(tmp_path)

    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=1,
            allowed_paths=frozenset({"allowed.txt"}),  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("status", [None, [], {}])
def test_release_manifest_refuses_non_string_status(tmp_path: Path, status: object) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=1,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    manifest["paths"][0]["status"] = status

    with pytest.raises(ReleaseScopeError, match="path_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=1,
            allowed_paths=frozenset({"allowed.txt"}),
        )


@pytest.mark.parametrize("field", ["ci_run_id", "ci_run_attempt"])
def test_release_manifest_refuses_missing_ci_run_identity(tmp_path: Path, field: str) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=2,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    del manifest[field]

    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=2,
            allowed_paths=frozenset({"allowed.txt"}),
        )


@pytest.mark.parametrize(
    ("field", "expected", "different"),
    [("ci_run_id", 10, 11), ("ci_run_attempt", 2, 3)],
)
def test_release_manifest_refuses_divergent_ci_run_identity(
    tmp_path: Path, field: str, expected: int, different: int,
) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=2,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    manifest[field] = different

    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=expected if field == "ci_run_id" else 10,
            ci_run_attempt=expected if field == "ci_run_attempt" else 2,
            allowed_paths=frozenset({"allowed.txt"}),
        )


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        (field, value)
        for field in ("ci_run_id", "ci_run_attempt")
        for value in (True, 10.0, "10", None)
    ],
)
def test_release_manifest_refuses_invalid_ci_run_identity_types(
    tmp_path: Path, field: str, invalid_value: object,
) -> None:
    root, base, target = repository(tmp_path)
    manifest = create_release_manifest(
        root, base_sha=base, target_sha=target, run_id=1,
        ci_run_id=10, ci_run_attempt=2,
        allowed_paths=frozenset({"allowed.txt"}),
    )
    manifest[field] = invalid_value

    with pytest.raises(ReleaseScopeError, match="identity_invalid"):
        verify_release_manifest(
            root, manifest, target_sha=target, run_id=1,
            ci_run_id=10, ci_run_attempt=2,
            allowed_paths=frozenset({"allowed.txt"}),
        )


@pytest.mark.parametrize("target", BUNDLE_TARGETS)
def test_built_image_requires_exact_revision_target_and_platform(target):
    metadata = [{"Id": "sha256:" + "a" * 64, "Os": "linux", "Architecture": "arm64",
                 "Config": {"Labels": {"org.opencontainers.image.revision": SHA,
                                        "com.markina-gallery.build-target": target}}}]
    assert verify_built_image(metadata, target_sha=SHA, target=target) == "sha256:" + "a" * 64
    for field, wrong in (("Os", "windows"), ("Architecture", "amd64"), ("Id", "mutable-tag"),
                         ("Config", None)):
        with pytest.raises(ReleaseScopeError):
            verify_built_image([metadata[0] | {field: wrong}], target_sha=SHA, target=target)
    for key in ("org.opencontainers.image.revision", "com.markina-gallery.build-target"):
        labels = metadata[0]["Config"]["Labels"] | {key: "different"}
        with pytest.raises(ReleaseScopeError):
            verify_built_image([metadata[0] | {"Config": {"Labels": labels}}], target_sha=SHA, target=target)
    for malformed in ([], metadata * 2, {}, [None]):
        with pytest.raises(ReleaseScopeError):
            verify_built_image(malformed, target_sha=SHA, target=target)


def test_bundle_builds_use_backend_context_and_verify_images_before_save():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".github/workflows/global-postgresql-backup-release.yml").read_text(encoding="utf-8")
    build = text.split("      - name: Construir os quatro targets ARM64", 1)[1].split("      - name: Criar e verificar bundle", 1)[0]
    for target in ("migrate", "api-runtime", "backup-worker"):
        assert re.search(r"--target " + target + r"[^\n]+ backend$", build, re.MULTILINE)
    assert "verify-image" in build and build.index("verify-image") < build.index("docker save")
    assert "_verified_config()" in build and "smoke_backup_worker_tools.sh" in build
    assert "org.opencontainers.image.revision=$GITHUB_SHA" in build


@pytest.fixture
def imported_bundle(tmp_path):
    archive, manifest = release_bundle(tmp_path)
    bundle = tmp_path / "approved.bundle"
    digest = create_release_bundle(
        image_archive=archive, output=bundle, target_sha=SHA, run_id=9,
        source_manifest_sha256="c" * 64, image_ids=manifest["image_ids"],
    )
    verified = verify_release_bundle(
        bundle, expected_sha=SHA, run_id=9,
        source_manifest_sha256="c" * 64, expected_bundle_sha256=digest,
    )
    inspections = {
        target: [{"Id": image_id, "Os": "linux", "Architecture": "arm64",
                  "Config": {"Labels": {"org.opencontainers.image.revision": SHA,
                                         "com.markina-gallery.build-target": target}}}]
        for target, image_id in verified.image_ids
    }
    return bundle, verified, inspections


def test_imported_images_match_every_approved_bundle_identity_without_mutation(imported_bundle):
    _, verified, inspections = imported_bundle
    original = deepcopy(inspections)
    assert verify_imported_bundle_images(verified, inspections) == verified.image_ids
    assert inspections == original


@pytest.mark.parametrize("target", BUNDLE_TARGETS)
@pytest.mark.parametrize("fault", ["id", "revision", "role", "platform", "missing", "duplicate"])
def test_imported_image_divergence_is_refused_for_each_target(imported_bundle, target, fault):
    _, verified, inspections = imported_bundle
    if fault == "missing":
        inspections.pop(target)
    elif fault == "duplicate":
        inspections[target] *= 2
    elif fault == "id":
        inspections[target][0]["Id"] = "sha256:" + "f" * 64
    elif fault == "platform":
        inspections[target][0]["Architecture"] = "amd64"
    else:
        key = "org.opencontainers.image.revision" if fault == "revision" else "com.markina-gallery.build-target"
        inspections[target][0]["Config"]["Labels"][key] = "different"
    with pytest.raises(ReleaseScopeError):
        verify_imported_bundle_images(verified, inspections)


def test_imported_gate_refuses_unverified_receipt_extra_roles_and_incomplete_bindings(imported_bundle):
    _, verified, inspections = imported_bundle
    for malformed in (
        None, replace(verified, bundle_sha256=""), replace(verified, run_id=True),
        replace(verified, archive_size=0), replace(verified, image_ids=verified.image_ids[:-1]),
        replace(verified, image_ids=(verified.image_ids[0],) * 4),
    ):
        with pytest.raises(ReleaseScopeError):
            verify_imported_bundle_images(malformed, inspections)
    with pytest.raises(ReleaseScopeError):
        verify_imported_bundle_images(verified, inspections | {"db": inspections["api"]})


def test_imported_cli_verifies_bundle_before_accepting_inspection_evidence(imported_bundle, tmp_path, capsys):
    bundle, verified, inspections = imported_bundle
    evidence = tmp_path / "inspections.json"
    evidence.write_text(json.dumps(inspections), encoding="utf-8")
    args = ["verify-imported-images", "--bundle", str(bundle), "--bundle-sha256", verified.bundle_sha256,
            "--target-sha", SHA, "--run-id", "9", "--source-manifest-sha256", "c" * 64,
            "--inspections", str(evidence)]
    assert main(args) == 0
    assert capsys.readouterr().out.strip() == "release_imported_images_verified=4"
    bundle.write_bytes(b"tampered")
    assert main(args) == 1
    captured = capsys.readouterr()
    assert not captured.out and captured.err.strip() == "global_postgresql_backup_release_evidence_invalid"


@pytest.mark.parametrize("raw", [b"\xff", b'{"api":[],"api":[]}', b" " * (1024 * 1024 + 1)],
                         ids=["invalid-utf8", "duplicate-key", "oversized"])
def test_imported_cli_sanitizes_malformed_duplicate_or_oversized_inspections(
    imported_bundle, tmp_path, capsys, raw,
):
    bundle, verified, _ = imported_bundle
    evidence = tmp_path / "inspection.json"
    evidence.write_bytes(raw)
    assert main([
        "verify-imported-images", "--bundle", str(bundle), "--bundle-sha256", verified.bundle_sha256,
        "--target-sha", SHA, "--run-id", "9", "--source-manifest-sha256", "c" * 64,
        "--inspections", str(evidence),
    ]) == 1
    captured = capsys.readouterr()
    assert not captured.out and captured.err.strip() == "global_postgresql_backup_release_evidence_invalid"
