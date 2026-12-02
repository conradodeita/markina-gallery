"""Seleção tenant-scoped e resolução fail-closed de bindings de mídia fria.

Este módulo não cria credenciais nem acessa providers. O endpoint futuro deve
validar sessão/CSRF e fornecer somente uma seleção explícita do tenant atual.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    MediaArchiveCoordinator,
    MediaArchiveCycle,
    MediaArchiveEvent,
    MediaArchiveObject,
    MediaArchiveOperation,
    MediaArchiveProviderBinding,
    MediaArchiveProviderCredentialRef,
    PhotoFolder,
    Tenant,
    TenantAdmin,
    now,
)
from app.media_archive_guards import archive_blocker, lock_archive_scope
from app.media_archive_manifest import MediaArchiveManifestError, validate_stored_archive_manifest
from app.media_archive_storage import MediaArchiveStorage


class MediaArchiveProviderBindingError(ValueError):
    """Erro estável sem identidade, destino ou segredo nos detalhes."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class ResolvedMediaArchiveProvider:
    provider_id: UUID
    provider_kind: str
    destination_identity: str


def _binding_for_tenant(
    db: Session,
    *,
    tenant_id: UUID,
    provider_id: UUID,
    active_only: bool,
) -> MediaArchiveProviderBinding:
    query = select(MediaArchiveProviderBinding).where(
        MediaArchiveProviderBinding.id == provider_id,
        MediaArchiveProviderBinding.tenant_id == tenant_id,
    )
    if active_only:
        query = query.where(MediaArchiveProviderBinding.status == "active")
    binding = db.scalar(query.with_for_update())
    if binding is None:
        raise MediaArchiveProviderBindingError("provider_binding_unavailable")
    return binding


def _has_current_credential(db: Session, *, tenant_id: UUID, provider_id: UUID) -> bool:
    refs = list(db.scalars(select(MediaArchiveProviderCredentialRef).where(
        MediaArchiveProviderCredentialRef.tenant_id == tenant_id,
        MediaArchiveProviderCredentialRef.provider_id == provider_id,
        MediaArchiveProviderCredentialRef.status == "current",
    ).with_for_update().limit(2)))
    return len(refs) == 1 and bool(refs[0].secret_ref.strip())


def select_cycle_provider_and_queue_archive(
    db: Session,
    *,
    tenant_id: UUID,
    actor_admin_id: UUID,
    cycle_id: UUID,
    provider_id: UUID,
    idempotency_key: str,
) -> MediaArchiveOperation:
    """Seleciona um binding ativo e enfileira arquivo na mesma transação.

    A função somente faz flush; o chamador controla commit/rollback da sessão.
    Ela não confia em `tenant_id` sozinho: exige vínculo ativo do ator.
    """
    if not isinstance(idempotency_key, str) or not 1 <= len(idempotency_key) <= 200:
        raise MediaArchiveProviderBindingError("idempotency_key_invalid")
    membership = db.scalar(select(TenantAdmin).where(
        TenantAdmin.tenant_id == tenant_id,
        TenantAdmin.admin_user_id == actor_admin_id,
        TenantAdmin.active.is_(True),
    ))
    if membership is None:
        raise MediaArchiveProviderBindingError("tenant_actor_unavailable")

    coordinator = db.scalar(select(MediaArchiveCoordinator).where(
        MediaArchiveCoordinator.id == 1,
    ).with_for_update())
    if coordinator is None:
        raise MediaArchiveProviderBindingError("archive_coordinator_unavailable")

    cycle = db.scalar(select(MediaArchiveCycle).where(
        MediaArchiveCycle.id == cycle_id,
        MediaArchiveCycle.tenant_id == tenant_id,
    ).with_for_update())
    if cycle is None:
        raise MediaArchiveProviderBindingError("cycle_unavailable")

    latest_cycle_id = db.scalar(select(MediaArchiveCycle.id).where(
        MediaArchiveCycle.tenant_id == tenant_id,
        MediaArchiveCycle.folder_id == cycle.folder_id,
    ).order_by(MediaArchiveCycle.cycle_number.desc()).limit(1))
    if latest_cycle_id != cycle.id or cycle.archived_at is not None or cycle.manifest:
        raise MediaArchiveProviderBindingError("cycle_not_selectable")

    folder = db.scalar(select(PhotoFolder).where(
        PhotoFolder.id == cycle.folder_id,
        PhotoFolder.tenant_id == tenant_id,
        PhotoFolder.parent_gallery_id == cycle.parent_gallery_id,
    ))
    locked_scope = lock_archive_scope(db, folder) if folder is not None else None
    tenant_status = db.scalar(select(Tenant.status).where(Tenant.id == tenant_id))
    if locked_scope is None or tenant_status != "active":
        raise MediaArchiveProviderBindingError("archive_scope_unavailable")
    locked_folder, _gallery = locked_scope
    if archive_blocker(db, locked_folder, at=now()) is not None:
        raise MediaArchiveProviderBindingError("cycle_not_eligible")

    prior = db.scalar(select(MediaArchiveOperation).where(
        MediaArchiveOperation.tenant_id == tenant_id,
        MediaArchiveOperation.idempotency_key == idempotency_key,
    ))
    if prior is not None:
        details = prior.details if isinstance(prior.details, dict) else {}
        if (
            prior.cycle_id == cycle_id
            and prior.operation_type == "archive"
            and prior.actor_admin_id == actor_admin_id
            and details.get("provider_id") == str(provider_id)
        ):
            return prior
        raise MediaArchiveProviderBindingError("idempotency_key_conflict")

    if cycle.state != "local":
        raise MediaArchiveProviderBindingError("cycle_not_selectable")
    if cycle.provider_id is not None:
        if cycle.provider_id != provider_id:
            raise MediaArchiveProviderBindingError("cycle_provider_immutable")
        raise MediaArchiveProviderBindingError("provider_selection_inconsistent")

    active_operation = db.scalar(select(MediaArchiveOperation).where(
        MediaArchiveOperation.tenant_id == tenant_id,
        MediaArchiveOperation.cycle_id == cycle_id,
        MediaArchiveOperation.status.in_(("queued", "processing", "reconciliation_required")),
    ).with_for_update())
    if active_operation is not None:
        raise MediaArchiveProviderBindingError("cycle_operation_active")

    binding = _binding_for_tenant(
        db, tenant_id=tenant_id, provider_id=provider_id, active_only=True,
    )
    if not _has_current_credential(db, tenant_id=tenant_id, provider_id=binding.id):
        raise MediaArchiveProviderBindingError("provider_credential_unavailable")

    cycle.provider_id = binding.id
    operation = MediaArchiveOperation(
        tenant_id=tenant_id,
        cycle_id=cycle.id,
        operation_type="archive",
        status="queued",
        idempotency_key=idempotency_key,
        actor_type="tenant",
        actor_admin_id=actor_admin_id,
        details={"provider_id": str(binding.id)},
    )
    db.add(operation)
    db.flush()
    db.add(MediaArchiveEvent(
        tenant_id=tenant_id,
        cycle_id=cycle.id,
        operation_id=operation.id,
        actor_type="tenant",
        actor_admin_id=actor_admin_id,
        event_type="archive_queued",
        cycle_state_before=cycle.state,
        cycle_state_after=cycle.state,
        operation_status_before=None,
        operation_status_after=operation.status,
        details={"provider_id": str(binding.id)},
    ))
    db.flush()
    return operation


def resolve_object_provider(
    db: Session,
    *,
    tenant_id: UUID,
    cycle_id: UUID,
    object_id: UUID,
) -> ResolvedMediaArchiveProvider:
    """Resolve provider por catálogo V2; V1 sem prova falha antes de transporte."""
    cycle = db.scalar(select(MediaArchiveCycle).where(
        MediaArchiveCycle.id == cycle_id,
        MediaArchiveCycle.tenant_id == tenant_id,
    ))
    obj = db.scalar(select(MediaArchiveObject).where(
        MediaArchiveObject.id == object_id,
        MediaArchiveObject.cycle_id == cycle_id,
        MediaArchiveObject.tenant_id == tenant_id,
    ))
    if cycle is None or obj is None:
        raise MediaArchiveProviderBindingError("archive_object_unavailable")
    if cycle.manifest_version == 1:
        raise MediaArchiveProviderBindingError("legacy_binding_unavailable")
    if cycle.manifest_version != 2:
        raise MediaArchiveProviderBindingError("manifest_version_unsupported")

    try:
        manifest, _encoded = validate_stored_archive_manifest(cycle)
    except MediaArchiveManifestError as exc:
        raise MediaArchiveProviderBindingError("manifest_invalid") from exc

    provider_id = cycle.provider_id
    if (
        provider_id is None
        or obj.provider_id != provider_id
        or not isinstance(manifest, dict)
        or manifest.get("schema_version") != 2
        or manifest.get("tenant_id") != str(tenant_id)
        or manifest.get("cycle_id") != str(cycle_id)
        or manifest.get("provider_id") != str(provider_id)
    ):
        raise MediaArchiveProviderBindingError("provider_identity_mismatch")
    objects = manifest.get("objects")
    if not isinstance(objects, list):
        raise MediaArchiveProviderBindingError("manifest_objects_invalid")
    matches = [
        item for item in objects
        if isinstance(item, dict) and item.get("object_id") == str(object_id)
    ]
    if len(matches) != 1:
        raise MediaArchiveProviderBindingError("manifest_object_binding_mismatch")
    manifest_object = matches[0]
    catalog_object = {
        "provider_id": str(obj.provider_id),
        "source_ref": obj.source_ref,
        "object_type": obj.object_type,
        "mime_type": obj.mime_type,
        "size_bytes": obj.size_bytes,
        "sha256": obj.sha256,
        "remote_object_id": obj.remote_object_id,
    }
    if manifest_object.get("provider_id") != str(provider_id) or any(
        manifest_object.get(key) != value for key, value in catalog_object.items()
    ):
        raise MediaArchiveProviderBindingError("manifest_object_binding_mismatch")

    binding = _binding_for_tenant(
        db, tenant_id=tenant_id, provider_id=provider_id, active_only=False,
    )
    if not _has_usable_credential(db, tenant_id=tenant_id, provider_id=binding.id):
        raise MediaArchiveProviderBindingError("provider_credential_unavailable")
    return ResolvedMediaArchiveProvider(
        provider_id=binding.id,
        provider_kind=binding.provider_kind,
        destination_identity=binding.destination_identity,
    )


def resolve_manifest_provider(
    db: Session,
    *,
    tenant_id: UUID,
    cycle_id: UUID,
    object_id: UUID,
    action: str,
) -> ResolvedMediaArchiveProvider:
    """Resolve the cycle manifest row; it is intentionally absent from V2 items."""
    if action not in {"archive", "restore", "delete_remote"}:
        raise MediaArchiveProviderBindingError("provider_action_invalid")
    cycle = db.scalar(select(MediaArchiveCycle).where(
        MediaArchiveCycle.id == cycle_id,
        MediaArchiveCycle.tenant_id == tenant_id,
    ))
    obj = db.scalar(select(MediaArchiveObject).where(
        MediaArchiveObject.id == object_id,
        MediaArchiveObject.cycle_id == cycle_id,
        MediaArchiveObject.tenant_id == tenant_id,
    ))
    if cycle is None or obj is None or obj.object_type != "manifest":
        raise MediaArchiveProviderBindingError("archive_manifest_unavailable")
    if cycle.manifest_version != 2 or cycle.provider_id is None or obj.provider_id != cycle.provider_id:
        raise MediaArchiveProviderBindingError("legacy_binding_unavailable")
    try:
        manifest, encoded = validate_stored_archive_manifest(cycle)
    except MediaArchiveManifestError as exc:
        raise MediaArchiveProviderBindingError("manifest_invalid") from exc
    if (
        manifest.get("provider_id") != str(cycle.provider_id)
        or manifest.get("tenant_id") != str(tenant_id)
        or manifest.get("cycle_id") != str(cycle_id)
        or obj.mime_type != "application/json"
        or obj.size_bytes != len(encoded)
        or obj.sha256 != sha256(encoded).hexdigest()
        or (action != "archive" and not obj.remote_object_id)
    ):
        raise MediaArchiveProviderBindingError("manifest_object_binding_mismatch")
    binding = _binding_for_tenant(
        db, tenant_id=tenant_id, provider_id=cycle.provider_id, active_only=False,
    )
    if not _has_usable_credential(db, tenant_id=tenant_id, provider_id=binding.id):
        raise MediaArchiveProviderBindingError("provider_credential_unavailable")
    return ResolvedMediaArchiveProvider(
        provider_id=binding.id,
        provider_kind=binding.provider_kind,
        destination_identity=binding.destination_identity,
    )


def resolve_archive_object_provider(
    db: Session,
    *,
    tenant_id: UUID,
    cycle_id: UUID,
    object_id: UUID,
) -> ResolvedMediaArchiveProvider:
    """Resolve an archive object before/after manifest V2 exists; never guess V1."""
    cycle = db.scalar(select(MediaArchiveCycle).where(
        MediaArchiveCycle.id == cycle_id,
        MediaArchiveCycle.tenant_id == tenant_id,
    ))
    obj = db.scalar(select(MediaArchiveObject).where(
        MediaArchiveObject.id == object_id,
        MediaArchiveObject.cycle_id == cycle_id,
        MediaArchiveObject.tenant_id == tenant_id,
    ))
    if cycle is None or obj is None or cycle.provider_id is None or obj.provider_id != cycle.provider_id:
        raise MediaArchiveProviderBindingError("provider_identity_mismatch")
    if obj.object_type == "manifest":
        return resolve_manifest_provider(
            db,
            tenant_id=tenant_id,
            cycle_id=cycle_id,
            object_id=object_id,
            action="archive",
        )
    if cycle.manifest:
        return resolve_object_provider(
            db, tenant_id=tenant_id, cycle_id=cycle_id, object_id=object_id,
        )
    if cycle.manifest_version != 1 or cycle.state not in {"local", "archiving"}:
        raise MediaArchiveProviderBindingError("legacy_binding_unavailable")
    binding = _binding_for_tenant(
        db, tenant_id=tenant_id, provider_id=cycle.provider_id, active_only=False,
    )
    if not _has_usable_credential(db, tenant_id=tenant_id, provider_id=binding.id):
        raise MediaArchiveProviderBindingError("provider_credential_unavailable")
    return ResolvedMediaArchiveProvider(
        provider_id=binding.id,
        provider_kind=binding.provider_kind,
        destination_identity=binding.destination_identity,
    )


def _has_usable_credential(db: Session, *, tenant_id: UUID, provider_id: UUID) -> bool:
    refs = list(db.scalars(select(MediaArchiveProviderCredentialRef).where(
        MediaArchiveProviderCredentialRef.tenant_id == tenant_id,
        MediaArchiveProviderCredentialRef.provider_id == provider_id,
        MediaArchiveProviderCredentialRef.status.in_(("current", "retained")),
    ).limit(2)))
    return bool(refs) and all(isinstance(ref.secret_ref, str) and ref.secret_ref.strip() for ref in refs)


class ProviderStorageRouter:
    """Maps a proven object binding to an injected adapter; it never resolves secrets."""

    _REQUIRED_METHODS = ("upload_object", "read_object", "download_object", "delete_object")

    def __init__(self, storage_by_provider: Mapping[UUID, MediaArchiveStorage]) -> None:
        if not isinstance(storage_by_provider, Mapping) or not storage_by_provider:
            raise TypeError("O registro de providers precisa conter adapters explícitos.")
        adapters: dict[UUID, MediaArchiveStorage] = {}
        for provider_id, storage in storage_by_provider.items():
            if not isinstance(provider_id, UUID) or storage is None or any(
                not callable(getattr(storage, method, None)) for method in self._REQUIRED_METHODS
            ):
                raise TypeError("O registro contém binding ou adapter inválido.")
            adapters[provider_id] = storage
        self._storage_by_provider = adapters

    @property
    def provider_ids(self) -> frozenset[UUID]:
        return frozenset(self._storage_by_provider)

    def resolve(
        self,
        db: Session,
        *,
        tenant_id: UUID,
        cycle_id: UUID,
        object_id: UUID,
        action: str,
    ) -> MediaArchiveStorage:
        if action == "archive":
            provider = resolve_archive_object_provider(
                db, tenant_id=tenant_id, cycle_id=cycle_id, object_id=object_id,
            )
        elif action in {"restore", "delete_remote"}:
            obj = db.scalar(select(MediaArchiveObject).where(
                MediaArchiveObject.id == object_id,
                MediaArchiveObject.tenant_id == tenant_id,
                MediaArchiveObject.cycle_id == cycle_id,
            ))
            if obj is None:
                raise MediaArchiveProviderBindingError("archive_object_unavailable")
            if obj.object_type == "manifest":
                provider = resolve_manifest_provider(
                    db,
                    tenant_id=tenant_id,
                    cycle_id=cycle_id,
                    object_id=object_id,
                    action=action,
                )
            else:
                provider = resolve_object_provider(
                    db, tenant_id=tenant_id, cycle_id=cycle_id, object_id=object_id,
                )
        else:
            raise MediaArchiveProviderBindingError("provider_action_invalid")
        storage = self._storage_by_provider.get(provider.provider_id)
        if storage is None:
            raise MediaArchiveProviderBindingError("provider_storage_unavailable")
        return storage


def provider_binding_error_code(exc: BaseException) -> str:
    """Converte falhas de implementação em código estável sem ecoar payload."""
    if isinstance(exc, MediaArchiveProviderBindingError):
        return exc.code
    return "provider_binding_unavailable"
