"""Processamento local de derivados privados do Pick-your-Pic."""

from __future__ import annotations

import os
from math import cos, hypot, radians, sin
from pathlib import Path, PurePosixPath

from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont, ImageOps
from PIL.MpoImagePlugin import MpoImageFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.acervo_context import owned_record
from app.auth import (
    BrandingSettings,
    DerivedGallery,
    MediaDerivative,
    MediaJob,
    ParentGallery,
    PhotoAsset,
    PhotoFolder,
    now,
)
from app.product_brand import DEFAULT_WATERMARK_TEXT

HIGHRES_SOURCE_MAX_PIXELS = 40_000_000

VARIANTS = {
    "thumbnail": (480, False),
    "client_preview": (1600, True),
    "admin_preview": (2000, False),
}


def is_photo_source_jpeg(image: Image.Image) -> bool:
    """Aceita JPEG simples e JPEG de câmera com somente miniaturas no índice MPF."""
    if image.format == "JPEG":
        return True
    if not isinstance(image, MpoImageFile) or not image.mpinfo:
        return False
    types = [entry["Attribute"]["MPType"] for entry in image.mpinfo.get(0xB002, ())]
    return (
        len(types) > 1
        and types[0] == "Baseline MP Primary Image"
        and all(kind in {
            "Large Thumbnail (VGA Equivalent)",
            "Large Thumbnail (Full HD Equivalent)",
        } for kind in types[1:])
    )


def source_root() -> Path:
    return Path(os.getenv("MEDIA_SOURCE_ROOT", "./media/source")).resolve()


def derivatives_root() -> Path:
    return Path(os.getenv("MEDIA_DERIVATIVES_ROOT", "./media/derivatives")).resolve()


def safe_source_path(photo: PhotoAsset) -> Path:
    media_namespace(photo.storage_key, photo.tenant_id)
    candidate = (source_root() / photo.storage_key).resolve()
    try:
        candidate.relative_to(source_root())
    except ValueError as exc:
        raise ValueError("Caminho de mídia inválido.") from exc
    media_namespace(candidate.relative_to(source_root()).as_posix(), photo.tenant_id)
    return candidate


def safe_source_path_from_credit_snapshot(storage_key: str, tenant_id) -> Path:
    """Resolve somente uma chave tenant-namespaced preservada pela operação financeira."""
    prefix = f"tenants/{tenant_id}/"
    key = PurePosixPath(storage_key)
    if (
        not storage_key.startswith(prefix)
        or "\\" in storage_key
        or key.is_absolute()
        or any(part in {".", ".."} for part in storage_key.split("/"))
    ):
        raise ValueError("Caminho de mídia inválido.")
    root = source_root()
    candidate = (root.joinpath(*key.parts)).resolve()
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Caminho de mídia inválido.") from exc
    media_namespace(relative.as_posix(), tenant_id)
    return candidate


def safe_derivative_path(derivative: MediaDerivative) -> Path:
    """Resolve um derivado persistido sem aceitar caminhos vindos do browser."""
    if not derivative.relative_path:
        raise ValueError("Prévia indisponível.")
    media_namespace(derivative.relative_path, derivative.tenant_id)
    candidate = (derivatives_root() / derivative.relative_path).resolve()
    try:
        candidate.relative_to(derivatives_root())
    except ValueError as exc:
        raise ValueError("Caminho de mídia inválido.") from exc
    media_namespace(candidate.relative_to(derivatives_root()).as_posix(), derivative.tenant_id)
    return candidate


def _watermark_font(font_file: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(font_file, size=size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()


def _watermark_text_metrics(
    text: str,
    *,
    font_file: str,
    size: int,
    shadow: bool,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, tuple[int, int, int, int], tuple[int, int], int]:
    font = _watermark_font(font_file, size)
    probe = Image.new("RGBA", (1, 1))
    left, top, right, bottom = ImageDraw.Draw(probe).textbbox((0, 0), text, font=font)
    shadow_offset = max(2, round(size * 0.025)) if shadow else 0
    gutter = max(5, shadow_offset + 3)
    layer_size = (
        max(1, right - left + (gutter * 2) + shadow_offset),
        max(1, bottom - top + (gutter * 2) + shadow_offset),
    )
    return font, (left, top, right, bottom), layer_size, gutter


def _rotated_size(size: tuple[int, int], angle: int) -> tuple[int, int]:
    if not angle:
        return size
    angle_radians = radians(abs(angle))
    width, height = size
    return (
        round((width * abs(cos(angle_radians))) + (height * abs(sin(angle_radians)))) + 2,
        round((width * abs(sin(angle_radians))) + (height * abs(cos(angle_radians)))) + 2,
    )


def _watermark_font_size(
    image_size: tuple[int, int],
    *,
    text: str,
    font_file: str,
    coverage: int,
    direction: str,
    angle: int,
    shadow: bool,
    margin: int,
) -> int:
    """Resolve a fonte pela cobertura do eixo e contém a camada rotacionada."""
    inner_width = max(1, image_size[0] - (margin * 2))
    inner_height = max(1, image_size[1] - (margin * 2))
    axis_length = {
        "horizontal": inner_width,
        "vertical": inner_height,
        "diagonal": hypot(inner_width, inner_height),
    }.get(direction, hypot(inner_width, inner_height))
    target_length = axis_length * coverage / 100
    low, high, best = 1, min(4096, max(image_size) * 4), 1
    while low <= high:
        candidate = (low + high) // 2
        _, (left, _, right, _), layer_size, _ = _watermark_text_metrics(
            text,
            font_file=font_file,
            size=candidate,
            shadow=shadow,
        )
        text_length = max(1, right - left)
        rotated_width, rotated_height = _rotated_size(layer_size, angle)
        if (
            text_length <= target_length
            and rotated_width <= inner_width
            and rotated_height <= inner_height
        ):
            best = candidate
            low = candidate + 1
        else:
            high = candidate - 1
    return best


def watermark(image: Image.Image, settings: BrandingSettings | None = None) -> Image.Image:
    """Incorpora uma marca textual e a grade opcional sem alterar a foto."""
    marked = image.convert("RGBA")
    text = (settings.watermark_text if settings else None) or os.getenv("MEDIA_WATERMARK_TEXT", DEFAULT_WATERMARK_TEXT)
    direction = (settings.watermark_direction if settings else None) or "diagonal"
    color = (settings.watermark_color if settings else None) or "#FFFFFF"
    try:
        rgb = tuple(int(color[index : index + 2], 16) for index in (1, 3, 5))
    except (ValueError, IndexError):
        rgb = (255, 255, 255)
    angle = {"horizontal": 0, "vertical": 90, "diagonal": 35}.get(direction, 35)
    coverage = max(10, min(96, (settings.watermark_size if settings else None) or 24))
    opacity = max(
        10, min(100, (settings.watermark_opacity if settings else None) or 42)
    )
    alpha = round(255 * opacity / 100)
    position = (settings.watermark_position if settings else None) or "middle-center"
    shadow = settings.watermark_shadow if settings else True
    security_lines = settings.watermark_security_lines if settings else False
    font_name = (settings.watermark_font if settings else None) or "sans-serif"
    font_file = {
        "sans-serif": "DejaVuSans.ttf",
        "serif": "DejaVuSerif.ttf",
        "monospace": "DejaVuSansMono.ttf",
        "DejaVuSans": "DejaVuSans.ttf",
        "DejaVuSerif": "DejaVuSerif.ttf",
    }.get(font_name, "DejaVuSans.ttf")
    margin = max(12, round(min(marked.size) * 0.025))
    font_size = _watermark_font_size(
        marked.size,
        text=text,
        font_file=font_file,
        coverage=coverage,
        direction=direction,
        angle=angle,
        shadow=shadow,
        margin=margin,
    )
    font, (left, top, _, _), layer_size, gutter = _watermark_text_metrics(
        text,
        font_file=font_file,
        size=font_size,
        shadow=shadow,
    )
    shadow_offset = max(2, round(font_size * 0.025)) if shadow else 0
    if security_lines:
        grid = Image.new("RGBA", marked.size, (0, 0, 0, 0))
        grid_draw = ImageDraw.Draw(grid)
        spacing = max(90, coverage * 5)
        line_alpha = max(24, round(alpha * 0.42))
        line_width = max(1, coverage // 18)
        for offset in range(-marked.height, marked.width + marked.height, spacing):
            grid_draw.line(
                (offset, 0, offset + marked.height, marked.height),
                fill=(*rgb, line_alpha),
                width=line_width,
            )
            grid_draw.line(
                (offset, marked.height, offset + marked.height, 0),
                fill=(*rgb, line_alpha),
                width=line_width,
            )
        marked.alpha_composite(grid)

    layer = Image.new("RGBA", layer_size, (0, 0, 0, 0))
    layer_draw = ImageDraw.Draw(layer)
    if shadow:
        layer_draw.text(
            (gutter + shadow_offset - left, gutter + shadow_offset - top),
            text,
            font=font,
            fill=(0, 0, 0, min(190, alpha)),
        )
    layer_draw.text((gutter - left, gutter - top), text, font=font, fill=(*rgb, alpha))
    if angle:
        layer = layer.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)

    horizontal, vertical = position.split("-", maxsplit=1)
    raw_anchor_x = {
        "left": margin,
        "center": (marked.width - layer.width) // 2,
        "right": marked.width - layer.width - margin,
    }.get(vertical, (marked.width - layer.width) // 2)
    raw_anchor_y = {
        "top": margin,
        "middle": (marked.height - layer.height) // 2,
        "bottom": marked.height - layer.height - margin,
    }.get(horizontal, (marked.height - layer.height) // 2)
    anchor_x = min(max(0, raw_anchor_x), max(0, marked.width - layer.width))
    anchor_y = min(max(0, raw_anchor_y), max(0, marked.height - layer.height))
    marked.alpha_composite(layer, (anchor_x, anchor_y))
    return marked.convert("RGB")


def require_media_photo(db: Session, photo: PhotoAsset) -> PhotoAsset:
    owner = photo.tenant_id
    fresh = owned_record(db, PhotoAsset, photo.id, tenant_id=owner)
    parent = db.scalar(
        select(ParentGallery)
        .where(
            ParentGallery.id == photo.parent_gallery_id,
            ParentGallery.tenant_id == owner,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ) if fresh else None
    folder = db.scalar(
        select(PhotoFolder)
        .where(PhotoFolder.id == photo.folder_id, PhotoFolder.tenant_id == owner)
        .with_for_update()
    ) if fresh else None
    private = owned_record(db, DerivedGallery, photo.derived_gallery_id, tenant_id=owner) if fresh and photo.derived_gallery_id else None
    if not fresh or not parent or not parent.active or parent.lifecycle_status != "active" or not folder or (photo.derived_gallery_id and not private):
        raise ValueError("Mídia indisponível.")
    from app.folder_access import folder_media_writes_allowed

    if not folder_media_writes_allowed(db, folder):
        raise ValueError("A pasta está em uma etapa de arquivamento e não aceita novas gravações.")
    return fresh


def media_namespace(key: str, tenant_id) -> None:
    if key.startswith("tenants/") and not key.startswith(f"tenants/{tenant_id}/"):
        raise ValueError("Caminho de mídia inválido.")


def enqueue_derivatives(db: Session, photo: PhotoAsset) -> MediaJob:
    photo = require_media_photo(db, photo)
    job = db.scalar(
        select(MediaJob).where(
            MediaJob.tenant_id == photo.tenant_id, MediaJob.photo_asset_id == photo.id, MediaJob.kind == "generate_derivatives"
        )
    )
    if not job:
        job = MediaJob(tenant_id=photo.tenant_id, photo_asset_id=photo.id, status="queued", attempts=0)
        db.add(job)
    elif job.status in {"completed", "failed"}:
        job.status = "queued"
        job.last_error = None
        from app.auth import PhotoAnalysis
        if db.get(PhotoAnalysis, photo.id):
            job.attempts = 0  # orçamento da nova geração/reenvio, não de toda a vida da foto
    return job


def generate_derivatives(
    db: Session,
    photo: PhotoAsset,
    job: MediaJob | None = None,
    *,
    variants: set[str] | None = None,
) -> list[MediaDerivative]:
    """Gera variantes JPEG sem EXIF; segura para reexecução da mesma foto."""
    from app.facial.lifecycle import analysis_for, cleanup_source, media_can_proceed
    from app.payment_availability import lock_payment_account

    # Mesma ordem da admissão: conta antes da galeria/pasta e das FKs dos derivados.
    lock_payment_account(db, photo.tenant_id, no_key_update=True)
    photo = require_media_photo(db, photo)
    owner = photo.tenant_id
    if job is not None:
        persisted = owned_record(db, MediaJob, job.id, tenant_id=owner)
        if not persisted or persisted.photo_asset_id != photo.id or persisted.kind != "generate_derivatives":
            raise ValueError("Job de mídia indisponível.")
        job = persisted

    if not media_can_proceed(db, photo.id, tenant_id=photo.tenant_id):
        raise ValueError("Análise facial ainda em processamento.")
    analysis = analysis_for(db, photo.id, lock=True, tenant_id=photo.tenant_id)
    job = job or enqueue_derivatives(db, photo)
    if job.status != "processing":
        job.status = "processing"
        job.attempts += 1
        job.updated_at = now()
    source = safe_source_path(photo)
    if analysis and analysis.deleted_at:
        clean = db.scalar(select(MediaDerivative).where(
            MediaDerivative.tenant_id == owner, MediaDerivative.photo_asset_id == photo.id,
            MediaDerivative.variant == "admin_preview", MediaDerivative.status == "ready"))
        if clean:
            source = safe_derivative_path(clean)
            variants = {"client_preview", "thumbnail"} if variants is None else variants - {"admin_preview"}
    if not source.is_file():
        job.status = "failed"
        job.last_error = "Arquivo de origem indisponível."
        db.commit()
        raise FileNotFoundError("Arquivo de origem indisponível.")
    try:
        # Serializa a geração com alterações da própria conta. Se uma geração começou
        # antes, a atualização aguardará o commit e a reenfileirará em seguida.
        settings = db.scalar(select(BrandingSettings).where(BrandingSettings.tenant_id == owner).with_for_update())
        with Image.open(source) as opened:
            original = ImageOps.exif_transpose(opened).convert("RGB")
            derivatives: list[MediaDerivative] = []
            selected_variants = set(VARIANTS) if variants is None else variants
            if not selected_variants or not selected_variants.issubset(VARIANTS):
                raise ValueError("Variantes de mídia inválidas.")
            for variant, (max_width, protected) in VARIANTS.items():
                if variant not in selected_variants:
                    continue
                rendered = original.copy()
                if analysis:
                    edge = 480 if variant == "thumbnail" else 1980
                    rendered.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                else:
                    rendered.thumbnail((max_width, max_width * 2), Image.Resampling.LANCZOS)
                if protected:
                    rendered = watermark(rendered, settings)
                derivative = db.scalar(select(MediaDerivative).where(
                    MediaDerivative.tenant_id == owner, MediaDerivative.photo_asset_id == photo.id,
                    MediaDerivative.variant == variant))
                key = derivative.relative_path if derivative and derivative.relative_path else f"tenants/{owner}/photos/{photo.id}/{variant}.jpg"
                media_namespace(key, owner)
                destination = (derivatives_root() / key).resolve()
                destination.relative_to(derivatives_root())
                media_namespace(destination.relative_to(derivatives_root()).as_posix(), owner)
                destination.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination.with_suffix(".tmp")
                if analysis:
                    save_presentation_jpeg(rendered, temporary)
                else:
                    rendered.save(temporary, format="JPEG", quality=85, optimize=True)
                try:
                    require_media_photo(db, photo)
                except (HTTPException, ValueError):
                    temporary.unlink(missing_ok=True)
                    raise
                temporary.replace(destination)
                if not derivative:
                    derivative = MediaDerivative(tenant_id=owner, photo_asset_id=photo.id, variant=variant)
                    db.add(derivative)
                derivative.relative_path = destination.relative_to(derivatives_root()).as_posix()
                derivative.status = "ready"
                derivative.width, derivative.height = rendered.size
                derivative.updated_at = now()
                derivatives.append(derivative)
        require_media_photo(db, photo)
        job.status = "completed"
        job.last_error = None
        job.updated_at = now()
        folder = owned_record(db, PhotoFolder, photo.folder_id, tenant_id=owner)
        if folder and folder.purpose == "content":
            from app.payment_availability import can_publish_gallery
            parent = owned_record(db, ParentGallery, folder.parent_gallery_id, tenant_id=owner)
            if parent and can_publish_gallery(db, parent):
                photo.available = True
                if folder.status == "preparing":
                    from app.folder_deadlines import start_folder_access_deadline

                    folder.status = "released"
                    start_folder_access_deadline(folder)
            elif folder.status == "preparing":
                photo.available = False
        facial_analysis_preview = next(
            (
                derivative
                for derivative in derivatives
                if derivative.variant == "admin_preview"
            ),
            None,
        )
        if facial_analysis_preview:
            from app.facial.indexing import enqueue_photo_index_if_eligible

            enqueue_photo_index_if_eligible(
                db,
                photo,
                facial_analysis_preview,
                derivative_path=safe_derivative_path(facial_analysis_preview),
            )
        db.commit()
        from app.preview_adjustment.service import enqueue_after_derivatives

        enqueue_after_derivatives(db, photo.id, tenant_id=owner)
        try:
            cleanup_source(db, photo.id, tenant_id=photo.tenant_id)
            db.commit()
        except (OSError, ValueError):
            db.rollback()  # artefatos já concluídos; a manutenção retenta o descarte
        return derivatives
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        # Uma falha no flush invalida a transação; não ocultar o erro original
        # com PendingRollbackError ao registrar a falha do job durável.
        if not db.is_active:
            db.rollback()
        job.status = "failed"
        job.last_error = "Falha ao gerar derivados."
        job.updated_at = now()
        db.commit()
        raise


def save_presentation_jpeg(image: Image.Image, destination: Path, *, target_bytes=250_000):
    """Alvo flexível: nunca reduzir abaixo de quality=75 para caber em 250 KB."""
    from io import BytesIO
    for quality in (90, 85, 80, 75):
        output = BytesIO()
        image.save(output, format="JPEG", quality=quality, optimize=True, exif=b"")
        payload = output.getvalue()
        if len(payload) <= target_bytes:
            break
    destination.write_bytes(payload)
