#!/usr/bin/env python3
"""Validadores locais e fail-closed do canal de release B1."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import stat
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SHA40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class ReleaseGateError(ValueError):
    """Evidência B1 ausente, ambígua ou incompatível."""


@dataclass(frozen=True)
class CapacityReceipt:
    support_sha: str
    fingerprint: str
    completeness: str


@dataclass(frozen=True)
class ReleaseBundleReceipt:
    target_sha: str
    run_id: int
    source_manifest_sha256: str
    image_ids: tuple[tuple[str, str], ...]
    archive_sha256: str
    archive_size: int
    bundle_sha256: str


class ReleaseScopeError(ValueError):
    """Snapshot/path/blob do candidato não pode ser provado."""


def validate_source_context(*, root: Path, ref: str, source_sha: str, run_sha: str,
                            ci_sha: str, ci_conclusion: str) -> None:
    """Valida contexto local equivalente ao gate validate-source do workflow."""
    if ref != "refs/heads/main":
        raise ReleaseGateError("release_ref_not_main")
    if not all(SHA40.fullmatch(value) for value in (source_sha, run_sha, ci_sha)):
        raise ReleaseGateError("release_sha_invalid")
    if source_sha != run_sha:
        raise ReleaseGateError("release_source_sha_mismatch")
    if ci_sha != source_sha:
        raise ReleaseGateError("release_ci_sha_mismatch")
    if ci_conclusion != "success":
        raise ReleaseGateError("release_ci_not_green")
    if not isinstance(root, Path) or not root.is_dir():
        raise ReleaseGateError("release_source_not_reachable_from_main")
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", source_sha, "refs/heads/main"],
            cwd=root, check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise ReleaseGateError("release_source_not_reachable_from_main") from None


CONTROL_PATHS = frozenset({
    "scripts/production-preflight-ssh-wrapper.sh",
    "openspec/changes/add-protected-global-postgresql-backup-release/writer-runtime-inventory-20261201.md",
    "backend/tests/test_preview_adjustment_worker_shutdown.py",
    "backend/app/preview_adjustment/worker.py",
    "scripts/deploy-prod-app-services.sh",
    "scripts/production_app_compose_bridge.py",
    "scripts/test_global_postgresql_backup_runtime.py",
    "scripts/global_postgresql_backup_runtime.py",
    ".github/workflows/global-postgresql-backup-release.yml",
    "backend/Dockerfile",
    "backend/app/global_postgresql_backup_release_migration.py",
    "backend/tests/test_backup_tools_packaging.py",
    "backend/tests/test_global_postgresql_backup_release_migration.py",
    "openspec/changes/add-protected-global-postgresql-backup-release/.openspec.yaml",
    "openspec/changes/add-protected-global-postgresql-backup-release/design.md",
    "openspec/changes/add-protected-global-postgresql-backup-release/path-allowlists.md",
    "openspec/changes/add-protected-global-postgresql-backup-release/proposal.md",
    "openspec/changes/add-protected-global-postgresql-backup-release/specs/deployment-operations/spec.md",
    "openspec/changes/add-protected-global-postgresql-backup-release/tasks.md",
    "openspec/changes/add-protected-global-postgresql-backup-release/validation.md",
    "scripts/global_postgresql_backup_release.py",
    "scripts/test_global_postgresql_backup_release.py",
})

BUNDLE_SCHEMA = "pyp-global-postgresql-backup-bundle-v1"
BUNDLE_TARGETS = ("migrate", "api", "web", "backup-worker")
BUNDLE_MANIFEST_MAX_BYTES = 64 * 1024
BUNDLE_ARCHIVE_NAME = "images.tar.gz"
BUNDLE_MANIFEST_NAME = "manifest.json"


def verify_built_image(metadata: object, *, target_sha: str, target: str) -> str:
    """Confere a imagem local antes do save; tags não comprovam revisão."""
    if (not isinstance(target_sha, str) or not SHA40.fullmatch(target_sha)
            or target not in BUNDLE_TARGETS
            or not isinstance(metadata, list) or len(metadata) != 1
            or not isinstance(metadata[0], dict)):
        raise ReleaseScopeError("release_image_identity_invalid")
    image = metadata[0]
    config = image.get("Config")
    labels = config.get("Labels") if isinstance(config, dict) else None
    image_id = image.get("Id")
    if (not isinstance(image_id, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id)
            or image.get("Os") != "linux" or image.get("Architecture") != "arm64"
            or not isinstance(labels, dict)
            or labels.get("org.opencontainers.image.revision") != target_sha
            or labels.get("com.markina-gallery.build-target") != target):
        raise ReleaseScopeError("release_image_identity_invalid")
    return image_id


def verify_imported_bundle_images(
    receipt: ReleaseBundleReceipt, inspections: object,
) -> tuple[tuple[str, str], ...]:
    """Gate puro; o adapter deve fornecer recibo verificado e inspect sob lock."""
    if (not isinstance(receipt, ReleaseBundleReceipt)
            or not isinstance(receipt.target_sha, str) or not SHA40.fullmatch(receipt.target_sha)
            or type(receipt.run_id) is not int or receipt.run_id < 1
            or any(not isinstance(value, str) or not HEX64.fullmatch(value) for value in (
                receipt.source_manifest_sha256, receipt.archive_sha256, receipt.bundle_sha256,
            ))
            or type(receipt.archive_size) is not int or receipt.archive_size < 1
            or not isinstance(receipt.image_ids, tuple)
            or len(receipt.image_ids) != len(BUNDLE_TARGETS)
            or not isinstance(inspections, dict) or set(inspections) != set(BUNDLE_TARGETS)):
        raise ReleaseScopeError("release_imported_image_evidence_invalid")
    images: dict[str, str] = {}
    for item in receipt.image_ids:
        if (not isinstance(item, tuple) or len(item) != 2
                or not isinstance(item[0], str) or item[0] not in BUNDLE_TARGETS
                or item[0] in images or not isinstance(item[1], str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", item[1])):
            raise ReleaseScopeError("release_imported_image_evidence_invalid")
        images[item[0]] = item[1]
    if set(images) != set(BUNDLE_TARGETS) or len(set(images.values())) != len(BUNDLE_TARGETS):
        raise ReleaseScopeError("release_imported_image_evidence_invalid")
    for target in BUNDLE_TARGETS:
        observed = verify_built_image(inspections[target], target_sha=receipt.target_sha, target=target)
        if observed != images[target]:
            raise ReleaseScopeError("release_imported_image_id_mismatch")
    return tuple(sorted(images.items()))


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise ReleaseScopeError("release_git_evidence_unavailable") from None
    return result.stdout.strip()


def load_b1_allowlist(path: Path) -> frozenset[str]:
    text = path.read_text(encoding="utf-8")
    start_marker = "## B1 — backup global"
    end_marker = "## Paths compartilhados resolvidos"
    if text.count(start_marker) != 1 or text.count(end_marker) != 1:
        raise ReleaseScopeError("release_allowlist_section_invalid")
    section = text.split(start_marker, 1)[1].split(end_marker, 1)[0]
    paths = frozenset(re.findall(r"(?m)^- `([^`]+)`$", section)) | CONTROL_PATHS
    if not paths:
        raise ReleaseScopeError("release_allowlist_empty")
    return paths


def load_b1_base_sha(path: Path) -> str:
    """Lê a base explicitamente revisada na linha B1 da allowlist versionada."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines()
             if line.startswith("| B1: #443 backup global |")]
    if len(lines) != 1:
        raise ReleaseScopeError("release_allowlist_base_invalid")
    fields = [field.strip().strip("`") for field in lines[0].strip("|").split("|")]
    if len(fields) != 5 or not SHA40.fullmatch(fields[2]):
        raise ReleaseScopeError("release_allowlist_base_invalid")
    return fields[2]


def _blob_at(root: Path, revision: str, path: str) -> str:
    blob = _git(root, "rev-parse", f"{revision}:{path}")
    if not re.fullmatch(r"[0-9a-f]{40}", blob):
        raise ReleaseScopeError("release_blob_invalid")
    return blob


def create_release_manifest(root: Path, *, base_sha: str, target_sha: str,
                            run_id: int, ci_run_id: int, ci_run_attempt: int,
                            allowed_paths: frozenset[str]) -> dict[str, Any]:
    if not SHA40.fullmatch(base_sha) or not SHA40.fullmatch(target_sha):
        raise ReleaseScopeError("release_sha_invalid")
    if type(run_id) is not int or run_id < 1:
        raise ReleaseScopeError("release_run_id_invalid")
    if (type(ci_run_id) is not int or ci_run_id < 1
            or type(ci_run_attempt) is not int or ci_run_attempt < 1):
        raise ReleaseScopeError("release_ci_run_identity_invalid")
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", base_sha, target_sha],
            cwd=root, check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise ReleaseScopeError("release_base_not_ancestor") from None

    changed: list[dict[str, str]] = []
    for line in _git(root, "diff", "--name-status", "--no-renames", base_sha, target_sha).splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] not in {"A", "M", "D"}:
            raise ReleaseScopeError("release_diff_status_invalid")
        status, path = fields
        if path not in allowed_paths:
            raise ReleaseScopeError("release_path_outside_allowlist")
        blob_revision = base_sha if status == "D" else target_sha
        changed.append({"path": path, "status": status, "git_blob": _blob_at(root, blob_revision, path)})
    if not changed:
        raise ReleaseScopeError("release_candidate_has_no_changes")
    return {
        "schema": "pyp-global-postgresql-backup-release-v2",
        "base_sha": base_sha,
        "target_sha": target_sha,
        "run_id": run_id,
        "ci_run_id": ci_run_id,
        "ci_run_attempt": ci_run_attempt,
        "paths": changed,
    }


def verify_release_manifest(root: Path, manifest: dict[str, Any], *, target_sha: str,
                            run_id: int, ci_run_id: int, ci_run_attempt: int,
                            allowed_paths: frozenset[str]) -> str:
    if (not isinstance(manifest, dict)
            or set(manifest) != {"schema", "base_sha", "target_sha", "run_id", "ci_run_id",
                                "ci_run_attempt", "paths"}
            or manifest.get("schema") != "pyp-global-postgresql-backup-release-v2"
            or manifest.get("target_sha") != target_sha
            or type(manifest.get("run_id")) is not int
            or manifest.get("run_id") != run_id
            or type(manifest.get("ci_run_id")) is not int
            or manifest.get("ci_run_id") != ci_run_id
            or type(manifest.get("ci_run_attempt")) is not int
            or manifest.get("ci_run_attempt") != ci_run_attempt
            or not SHA40.fullmatch(target_sha)
            or not SHA40.fullmatch(str(manifest.get("base_sha", "")))
            or type(run_id) is not int or run_id < 1
            or type(ci_run_id) is not int or ci_run_id < 1
            or type(ci_run_attempt) is not int or ci_run_attempt < 1
            or not isinstance(manifest.get("paths"), list) or not manifest["paths"]):
        raise ReleaseScopeError("release_manifest_identity_invalid")
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", manifest["base_sha"], target_sha],
            cwd=root, check=True, capture_output=True, text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise ReleaseScopeError("release_base_not_ancestor") from None

    seen: set[str] = set()
    normalized: list[dict[str, str]] = []
    for item in manifest["paths"]:
        if (not isinstance(item, dict) or set(item) != {"path", "status", "git_blob"}
                or not isinstance(item["path"], str) or item["path"] not in allowed_paths
                or not isinstance(item["status"], str) or item["status"] not in {"A", "M", "D"}
                or not isinstance(item["git_blob"], str)
                or not re.fullmatch(r"[0-9a-f]{40}", item["git_blob"])
                or item["path"] in seen):
            raise ReleaseScopeError("release_manifest_path_invalid")
        seen.add(item["path"])
        blob_revision = manifest["base_sha"] if item["status"] == "D" else target_sha
        if _blob_at(root, blob_revision, item["path"]) != item["git_blob"]:
            raise ReleaseScopeError("release_manifest_blob_mismatch")
        normalized.append(item)

    actual = _git(root, "diff", "--name-status", "--no-renames", manifest["base_sha"], target_sha)
    actual_paths = [tuple(line.split("\t", 1)) for line in actual.splitlines()]
    expected_paths = [(item["status"], item["path"]) for item in normalized]
    if sorted(actual_paths) != sorted(expected_paths):
        raise ReleaseScopeError("release_manifest_paths_mismatch")
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def render_release_manifest_review_summary(
    root: Path, manifest: dict[str, Any], *, target_sha: str, run_id: int,
    ci_run_id: int, ci_run_attempt: int, allowed_paths: frozenset[str],
) -> str:
    """Valida o manifesto antes de expor seus paths/blobs no resumo de revisão."""
    digest = verify_release_manifest(
        root, manifest, target_sha=target_sha, run_id=run_id,
        ci_run_id=ci_run_id, ci_run_attempt=ci_run_attempt,
        allowed_paths=allowed_paths,
    )
    rows = sorted(manifest["paths"], key=lambda item: item["path"])
    lines = [
        f"release_manifest_sha256={digest}",
        "",
        "### Paths e blobs Git do manifesto B1 verificado",
        "<table>",
        "<thead><tr><th>Status</th><th>Path</th><th>Git blob</th></tr></thead>",
        "<tbody>",
    ]
    for item in rows:
        status = html.escape(item["status"], quote=True)
        path = html.escape(item["path"], quote=True)
        blob = html.escape(item["git_blob"], quote=True)
        lines.append(
            f"<tr><td><code>{status}</code></td><td><code>{path}</code></td>"
            f"<td><code>{blob}</code></td></tr>"
        )
    lines.extend(["</tbody>", "</table>"])
    return "\n".join(lines)


def _unique_field(lines: list[str], name: str) -> str:
    values = [line.partition("=")[2] for line in lines if line.startswith(f"{name}=")]
    if len(values) != 1 or not values[0]:
        raise ReleaseGateError("capacity_receipt_field_missing_or_ambiguous")
    return values[0]


def parse_capacity_receipt(output: str, *, expected_sha: str,
                           requested_fingerprint: str) -> CapacityReceipt:
    """Vincula o recibo existente de inventário ao SHA e fingerprint revisados.

    O helper atual emite `backup_capacity_sha`, `backup_capacity_fingerprint`,
    `backup_capacity_inventory` e assessment `review_required`. Não imprime nem
    devolve o recibo integral ou qualquer campo de capacidade ao resumo.
    """
    if not SHA40.fullmatch(expected_sha):
        raise ReleaseGateError("release_sha_invalid")
    if not HEX64.fullmatch(requested_fingerprint):
        raise ReleaseGateError("capacity_fingerprint_invalid")
    lines = output.splitlines()
    expected_fields = {
        "backup_capacity_inventory", "backup_capacity_sha",
        "backup_capacity_fingerprint", "backup_capacity_assessment",
    }
    if (len(lines) != len(expected_fields)
            or any(line.partition("=")[0] not in expected_fields or "=" not in line for line in lines)):
        raise ReleaseGateError("capacity_receipt_field_missing_or_ambiguous")
    completeness = _unique_field(lines, "backup_capacity_inventory")
    support_sha = _unique_field(lines, "backup_capacity_sha")
    fingerprint = _unique_field(lines, "backup_capacity_fingerprint")
    assessment = _unique_field(lines, "backup_capacity_assessment")
    if completeness != "complete":
        raise ReleaseGateError("capacity_inventory_incomplete")
    if not SHA40.fullmatch(support_sha) or support_sha != expected_sha:
        raise ReleaseGateError("capacity_inventory_sha_mismatch")
    if not HEX64.fullmatch(fingerprint) or fingerprint != requested_fingerprint:
        raise ReleaseGateError("capacity_inventory_fingerprint_mismatch")
    if assessment != "review_required":
        raise ReleaseGateError("capacity_inventory_assessment_invalid")
    return CapacityReceipt(support_sha, fingerprint, completeness)


def _hash_regular_file(path: Path, *, unavailable: str, invalid: str) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            raise ReleaseScopeError(invalid)
        with os.fdopen(descriptor, "rb") as archive:
            while chunk := archive.read(1024 * 1024):
                size += len(chunk)
                digest.update(chunk)
    except OSError:
        raise ReleaseScopeError(unavailable) from None
    if size < 1:
        raise ReleaseScopeError(invalid)
    return digest.hexdigest(), size


def _hash_stream(stream: Any) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(1024 * 1024):
        size += len(chunk)
        digest.update(chunk)
    return digest.hexdigest(), size


def create_release_bundle_manifest(*, target_sha: str, run_id: int,
                                   source_manifest_sha256: str,
                                   image_ids: dict[str, str],
                                   image_archive: Path) -> dict[str, Any]:
    """Monta o manifesto B1; Image IDs e SHA do arquivo são campos distintos."""
    if (not isinstance(target_sha, str) or not SHA40.fullmatch(target_sha)
            or type(run_id) is not int or run_id < 1
            or not isinstance(source_manifest_sha256, str)
            or not HEX64.fullmatch(source_manifest_sha256)
            or not isinstance(image_archive, Path)
            or not isinstance(image_ids, dict) or set(image_ids) != set(BUNDLE_TARGETS)):
        raise ReleaseScopeError("release_bundle_identity_invalid")
    if any(not isinstance(value, str)
           or not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
           for value in image_ids.values()):
        raise ReleaseScopeError("release_bundle_image_id_invalid")
    archive_sha256, archive_size = _hash_regular_file(
        image_archive, unavailable="release_bundle_archive_unavailable",
        invalid="release_bundle_archive_invalid",
    )
    return {
        "schema": BUNDLE_SCHEMA,
        "target_sha": target_sha,
        "run_id": run_id,
        "source_manifest_sha256": source_manifest_sha256,
        "image_ids": dict(sorted(image_ids.items())),
        "image_archive_size": archive_size,
        "image_archive_sha256": archive_sha256,
    }


def verify_release_bundle_manifest(manifest: object, *, image_archive: Path | None,
                                   expected_sha: str, run_id: int,
                                   source_manifest_sha256: str,
                                   archive_metadata: tuple[str, int] | None = None) -> ReleaseBundleReceipt:
    """Falha fechado para bundle e Image IDs fora do SHA/run/manifest esperados."""
    if (not isinstance(expected_sha, str) or not SHA40.fullmatch(expected_sha)
            or type(run_id) is not int or run_id < 1
            or not isinstance(source_manifest_sha256, str)
            or not HEX64.fullmatch(source_manifest_sha256)
            or (image_archive is not None and not isinstance(image_archive, Path))
            or (image_archive is None and archive_metadata is None)
            or (image_archive is not None and archive_metadata is not None)
            or not isinstance(manifest, dict)
            or set(manifest) != {
                "schema", "target_sha", "run_id", "source_manifest_sha256",
                "image_ids", "image_archive_size", "image_archive_sha256",
            }
            or manifest.get("schema") != BUNDLE_SCHEMA
            or manifest.get("target_sha") != expected_sha
            or manifest.get("source_manifest_sha256") != source_manifest_sha256
            or type(manifest.get("run_id")) is not int
            or manifest.get("run_id") != run_id):
        raise ReleaseScopeError("release_bundle_identity_invalid")
    image_ids = manifest.get("image_ids")
    if (not isinstance(image_ids, dict) or set(image_ids) != set(BUNDLE_TARGETS)
            or any(not isinstance(value, str)
                   or not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
                   for value in image_ids.values())):
        raise ReleaseScopeError("release_bundle_image_id_invalid")
    size = manifest.get("image_archive_size")
    digest = manifest.get("image_archive_sha256")
    if archive_metadata is None:
        assert image_archive is not None
        actual_digest, actual_size = _hash_regular_file(
            image_archive, unavailable="release_bundle_archive_unavailable",
            invalid="release_bundle_archive_invalid",
        )
    else:
        actual_digest, actual_size = archive_metadata
    if (type(size) is not int or size != actual_size
            or not isinstance(digest, str) or not HEX64.fullmatch(digest)
            or digest != actual_digest):
        raise ReleaseScopeError("release_bundle_archive_mismatch")
    return ReleaseBundleReceipt(
        expected_sha, run_id, source_manifest_sha256,
        tuple(sorted(image_ids.items())), digest, size, "",
    )


def _bundle_json(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ReleaseScopeError("release_bundle_manifest_duplicate_key")
        result[key] = value
    return result


def create_release_bundle(*, image_archive: Path, output: Path, target_sha: str,
                          run_id: int, source_manifest_sha256: str,
                          image_ids: dict[str, str]) -> str:
    """Cria ZIP sem compressão adicional; o SHA retornado cobre o bundle inteiro."""
    if image_archive.resolve() == output.resolve() or output.exists():
        raise ReleaseScopeError("release_bundle_output_not_new")
    manifest = create_release_bundle_manifest(
        target_sha=target_sha, run_id=run_id,
        source_manifest_sha256=source_manifest_sha256,
        image_ids=image_ids, image_archive=image_archive,
    )
    encoded_manifest = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded_manifest) > BUNDLE_MANIFEST_MAX_BYTES:
        raise ReleaseScopeError("release_bundle_manifest_too_large")
    created = False
    try:
        with output.open("xb") as stream:
            created = True
            with zipfile.ZipFile(stream, mode="w", compression=zipfile.ZIP_STORED,
                                 allowZip64=True) as bundle:
                manifest_info = zipfile.ZipInfo(BUNDLE_MANIFEST_NAME)
                manifest_info.compress_type = zipfile.ZIP_STORED
                bundle.writestr(manifest_info, encoded_manifest)
                bundle.write(image_archive, BUNDLE_ARCHIVE_NAME,
                             compress_type=zipfile.ZIP_STORED)
        receipt = verify_release_bundle(
            output, expected_sha=target_sha, run_id=run_id,
            source_manifest_sha256=source_manifest_sha256,
        )
        if receipt.archive_size != manifest["image_archive_size"]:
            raise ReleaseScopeError("release_bundle_archive_mismatch")
        return receipt.bundle_sha256
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError):
        if created:
            output.unlink(missing_ok=True)
        if isinstance(sys.exc_info()[1], ReleaseScopeError):
            raise
        raise ReleaseScopeError("release_bundle_creation_failed") from None


def verify_release_bundle(path: Path, *, expected_sha: str, run_id: int,
                          source_manifest_sha256: str,
                          expected_bundle_sha256: str | None = None) -> ReleaseBundleReceipt:
    if (not isinstance(expected_sha, str) or not SHA40.fullmatch(expected_sha)
            or type(run_id) is not int or run_id < 1
            or not isinstance(source_manifest_sha256, str)
            or not HEX64.fullmatch(source_manifest_sha256)):
        raise ReleaseScopeError("release_bundle_identity_invalid")
    outer_sha256, _ = _hash_regular_file(
        path, unavailable="release_bundle_unavailable", invalid="release_bundle_invalid",
    )
    if (expected_bundle_sha256 is not None
            and (not isinstance(expected_bundle_sha256, str)
                 or not HEX64.fullmatch(expected_bundle_sha256)
                 or outer_sha256 != expected_bundle_sha256)):
        raise ReleaseScopeError("release_bundle_digest_mismatch")
    try:
        with zipfile.ZipFile(path, mode="r") as bundle:
            entries = bundle.infolist()
            if ([entry.filename for entry in entries]
                    != [BUNDLE_MANIFEST_NAME, BUNDLE_ARCHIVE_NAME]
                    or any(entry.compress_type != zipfile.ZIP_STORED for entry in entries)
                    or entries[0].file_size > BUNDLE_MANIFEST_MAX_BYTES):
                raise ReleaseScopeError("release_bundle_entries_invalid")
            with bundle.open(entries[0], mode="r") as manifest_stream:
                encoded_manifest = manifest_stream.read(BUNDLE_MANIFEST_MAX_BYTES + 1)
            if len(encoded_manifest) > BUNDLE_MANIFEST_MAX_BYTES:
                raise ReleaseScopeError("release_bundle_manifest_too_large")
            manifest = json.loads(encoded_manifest, object_pairs_hook=_bundle_json)
            if not isinstance(manifest, dict):
                raise ReleaseScopeError("release_bundle_identity_invalid")
            with bundle.open(entries[1], mode="r") as archive_stream:
                archive_sha256, archive_size = _hash_stream(archive_stream)
            receipt = verify_release_bundle_manifest(
                manifest, image_archive=None,
                expected_sha=expected_sha, run_id=run_id,
                source_manifest_sha256=source_manifest_sha256,
                archive_metadata=(archive_sha256, archive_size),
            )
    except (OSError, zipfile.BadZipFile, RuntimeError, json.JSONDecodeError):
        raise ReleaseScopeError("release_bundle_invalid") from None
    if (archive_size != receipt.archive_size or archive_sha256 != receipt.archive_sha256):
        raise ReleaseScopeError("release_bundle_archive_mismatch")
    return ReleaseBundleReceipt(
        receipt.target_sha, receipt.run_id, receipt.source_manifest_sha256,
        receipt.image_ids, receipt.archive_sha256, receipt.archive_size, outer_sha256,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    subparsers = parser.add_subparsers(dest="operation", required=True)
    manifest_parser = subparsers.add_parser("create-manifest", allow_abbrev=False)
    manifest_parser.add_argument("--base-sha", required=True)
    manifest_parser.add_argument("--target-sha", required=True)
    manifest_parser.add_argument("--run-id", required=True, type=int)
    manifest_parser.add_argument("--ci-run-id", required=True, type=int)
    manifest_parser.add_argument("--ci-run-attempt", required=True, type=int)
    manifest_parser.add_argument("--output", required=True, type=Path)
    manifest_parser.add_argument("--allowlist", type=Path)
    verify_parser = subparsers.add_parser("verify-manifest", allow_abbrev=False)
    verify_parser.add_argument("--manifest", required=True, type=Path)
    verify_parser.add_argument("--target-sha", required=True)
    verify_parser.add_argument("--run-id", required=True, type=int)
    verify_parser.add_argument("--ci-run-id", required=True, type=int)
    verify_parser.add_argument("--ci-run-attempt", required=True, type=int)
    verify_parser.add_argument("--allowlist", type=Path)
    review_parser = subparsers.add_parser("review-manifest", allow_abbrev=False)
    review_parser.add_argument("--manifest", required=True, type=Path)
    review_parser.add_argument("--target-sha", required=True)
    review_parser.add_argument("--run-id", required=True, type=int)
    review_parser.add_argument("--ci-run-id", required=True, type=int)
    review_parser.add_argument("--ci-run-attempt", required=True, type=int)
    review_parser.add_argument("--allowlist", type=Path)
    capacity_parser = subparsers.add_parser("verify-capacity", allow_abbrev=False)
    capacity_parser.add_argument("--receipt", required=True, type=Path)
    capacity_parser.add_argument("--target-sha", required=True)
    capacity_parser.add_argument("--fingerprint", required=True)
    source_parser = subparsers.add_parser("validate-source", allow_abbrev=False)
    source_parser.add_argument("--ref", required=True)
    source_parser.add_argument("--source-sha", required=True)
    source_parser.add_argument("--run-sha", required=True)
    source_parser.add_argument("--ci-sha", required=True)
    source_parser.add_argument("--ci-conclusion", required=True)
    base_parser = subparsers.add_parser("b1-base-sha", allow_abbrev=False)
    base_parser.add_argument("--allowlist", type=Path)
    image_parser = subparsers.add_parser("verify-image", allow_abbrev=False)
    image_parser.add_argument("--metadata", type=Path, required=True)
    image_parser.add_argument("--target-sha", required=True)
    image_parser.add_argument("--target", choices=BUNDLE_TARGETS, required=True)
    create_bundle_parser = subparsers.add_parser("create-bundle", allow_abbrev=False)
    create_bundle_parser.add_argument("--images-archive", required=True, type=Path)
    create_bundle_parser.add_argument("--output", required=True, type=Path)
    create_bundle_parser.add_argument("--target-sha", required=True)
    create_bundle_parser.add_argument("--run-id", required=True, type=int)
    create_bundle_parser.add_argument("--source-manifest-sha256", required=True)
    for target in BUNDLE_TARGETS:
        create_bundle_parser.add_argument(f"--{target}-image-id", required=True)
    verify_bundle_parser = subparsers.add_parser("verify-bundle", allow_abbrev=False)
    verify_bundle_parser.add_argument("--bundle", required=True, type=Path)
    verify_bundle_parser.add_argument("--bundle-sha256", required=True)
    verify_bundle_parser.add_argument("--target-sha", required=True)
    verify_bundle_parser.add_argument("--run-id", required=True, type=int)
    verify_bundle_parser.add_argument("--source-manifest-sha256", required=True)
    imported_parser = subparsers.add_parser("verify-imported-images", allow_abbrev=False)
    imported_parser.add_argument("--bundle", required=True, type=Path)
    imported_parser.add_argument("--bundle-sha256", required=True)
    imported_parser.add_argument("--target-sha", required=True)
    imported_parser.add_argument("--run-id", required=True, type=int)
    imported_parser.add_argument("--source-manifest-sha256", required=True)
    imported_parser.add_argument("--inspections", required=True, type=Path)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    default_allowlist = root / "openspec/changes/add-protected-global-postgresql-backup-release/path-allowlists.md"
    try:
        if args.operation == "verify-image":
            image_id = verify_built_image(
                json.loads(args.metadata.read_text(encoding="utf-8")),
                target_sha=args.target_sha, target=args.target,
            )
            print(f"release_image_id={image_id}")
            return 0
        if args.operation == "verify-capacity":
            receipt = parse_capacity_receipt(
                args.receipt.read_text(encoding="utf-8"),
                expected_sha=args.target_sha,
                requested_fingerprint=args.fingerprint,
            )
            print(f"backup_capacity_sha={receipt.support_sha}")
            print(f"backup_capacity_fingerprint={receipt.fingerprint}")
            print(f"backup_capacity_inventory={receipt.completeness}")
            return 0
        if args.operation == "validate-source":
            validate_source_context(
                root=root, ref=args.ref, source_sha=args.source_sha,
                run_sha=args.run_sha, ci_sha=args.ci_sha,
                ci_conclusion=args.ci_conclusion,
            )
            print("release_source_validation=complete")
            return 0
        if args.operation == "b1-base-sha":
            allowlist_path = args.allowlist or default_allowlist
            print(f"release_base_sha={load_b1_base_sha(allowlist_path)}")
            return 0
        if args.operation == "create-bundle":
            image_ids = {target: getattr(args, f"{target.replace('-', '_')}_image_id")
                         for target in BUNDLE_TARGETS}
            digest = create_release_bundle(
                image_archive=args.images_archive, output=args.output,
                target_sha=args.target_sha, run_id=args.run_id,
                source_manifest_sha256=args.source_manifest_sha256, image_ids=image_ids,
            )
            print(f"global_backup_bundle_sha256={digest}")
            print(f"global_backup_bundle_size={args.output.stat().st_size}")
            return 0
        if args.operation in {"verify-bundle", "verify-imported-images"}:
            receipt = verify_release_bundle(
                args.bundle, expected_sha=args.target_sha, run_id=args.run_id,
                source_manifest_sha256=args.source_manifest_sha256,
                expected_bundle_sha256=args.bundle_sha256,
            )
            if args.operation == "verify-imported-images":
                with args.inspections.open("rb") as source:
                    raw = source.read(1024 * 1024 + 1)
                if len(raw) > 1024 * 1024:
                    raise ReleaseScopeError("release_imported_image_evidence_invalid")
                images = verify_imported_bundle_images(
                    receipt, json.loads(raw, object_pairs_hook=_bundle_json),
                )
                print(f"release_imported_images_verified={len(images)}")
                return 0
            print(f"global_backup_bundle_sha256={receipt.bundle_sha256}")
            print(f"global_backup_bundle_targets={len(receipt.image_ids)}")
            for target, image_id in receipt.image_ids:
                print(f"image_{target}={image_id}")
            return 0
        allowlist_path = args.allowlist or default_allowlist
        allowed = load_b1_allowlist(allowlist_path)
        if args.operation == "create-manifest":
            manifest = create_release_manifest(
                root, base_sha=args.base_sha, target_sha=args.target_sha,
                run_id=args.run_id, ci_run_id=args.ci_run_id,
                ci_run_attempt=args.ci_run_attempt, allowed_paths=allowed,
            )
            args.output.write_bytes(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8"))
            digest = hashlib.sha256(args.output.read_bytes()).hexdigest()
            print(f"release_manifest_sha256={digest}")
            print(f"release_manifest_paths={len(manifest['paths'])}")
            return 0
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if args.operation == "review-manifest":
            print(render_release_manifest_review_summary(
                root, manifest, target_sha=args.target_sha, run_id=args.run_id,
                ci_run_id=args.ci_run_id, ci_run_attempt=args.ci_run_attempt,
                allowed_paths=allowed,
            ))
            return 0
        digest = verify_release_manifest(
            root, manifest, target_sha=args.target_sha, run_id=args.run_id,
            ci_run_id=args.ci_run_id, ci_run_attempt=args.ci_run_attempt,
            allowed_paths=allowed,
        )
        print(f"release_manifest_sha256={digest}")
        return 0
    except (OSError, UnicodeError, json.JSONDecodeError, ReleaseGateError, ReleaseScopeError):
        print("global_postgresql_backup_release_evidence_invalid", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
