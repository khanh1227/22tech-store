"""Product image validation, WebP variant generation, storage upload, and CRUD service."""
from __future__ import annotations

import io
from typing import Optional
import uuid
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import business_error
from app.integrations.storage import StorageBackend, get_storage
from app.models import Product, ProductImage, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_SIDE = 10_000
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
IMAGE_WIDTHS = (320, 800, 1600)


def _assert_safe_dimensions(width: int, height: int, *, max_pixels: int, max_side: int) -> None:
    if width <= 0 or height <= 0 or width > max_side or height > max_side or (width * height) > max_pixels:
        raise business_error(
            "VALIDATION_ERROR",
            f"Kích thước ảnh vượt quá giới hạn cho phép (tối đa {max_side}px/cạnh, {max_pixels} điểm ảnh)",
            422,
            {"width": width, "height": height, "max_pixels": max_pixels, "max_side": max_side},
        )


def validate_and_render_webp_variants(raw_bytes: bytes) -> tuple[int, int, dict[int, bytes]]:
    """Decode raw bytes via Pillow (ignoring extension), validate format/size, render 320/800/1600 WebP."""
    if not raw_bytes:
        raise business_error("VALIDATION_ERROR", "Tệp ảnh trống", 422)
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise business_error(
            "VALIDATION_ERROR",
            "Kích thước ảnh vượt quá giới hạn 5 MB",
            422,
            {"max_bytes": MAX_IMAGE_BYTES, "actual_bytes": len(raw_bytes)},
        )

    settings = get_settings()
    max_pixels = int(getattr(settings, "IMAGE_MAX_PIXELS", 40_000_000))
    max_side = int(getattr(settings, "IMAGE_MAX_SIDE", MAX_IMAGE_SIDE))
    Image.MAX_IMAGE_PIXELS = max_pixels

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw_bytes)) as probe:
                img_format = probe.format
                w, h = probe.size
                _assert_safe_dimensions(w, h, max_pixels=max_pixels, max_side=max_side)
                probe.verify()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise business_error(
            "VALIDATION_ERROR",
            "Ảnh có độ phân giải quá lớn (vượt quá giới hạn giải nén)",
            422,
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise business_error(
            "VALIDATION_ERROR",
            "Tệp ảnh không hợp lệ (chỉ chấp nhận JPEG, PNG hoặc WEBP)",
            422,
        ) from exc

    if img_format not in ALLOWED_IMAGE_FORMATS:
        raise business_error(
            "VALIDATION_ERROR",
            f"Định dạng ảnh không được hỗ trợ: {img_format}",
            422,
        )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw_bytes)) as img_loaded:
                w, h = img_loaded.size
                _assert_safe_dimensions(w, h, max_pixels=max_pixels, max_side=max_side)
                img_loaded.load()
                transposed = ImageOps.exif_transpose(img_loaded)
                has_alpha = transposed.mode in ("RGBA", "LA") or (
                    transposed.mode == "P" and "transparency" in transposed.info
                )
                normalized = transposed.convert("RGBA" if has_alpha else "RGB")
                orig_w, orig_h = normalized.size
                _assert_safe_dimensions(orig_w, orig_h, max_pixels=max_pixels, max_side=max_side)
                rendered: dict[int, bytes] = {}
                for target_w in IMAGE_WIDTHS:
                    if orig_w > target_w:
                        new_h = max(1, round(orig_h * target_w / orig_w))
                        resized = normalized.resize((target_w, new_h), Image.Resampling.LANCZOS)
                    else:
                        resized = normalized
                    buf = io.BytesIO()
                    resized.save(buf, format="WEBP", quality=85, method=4)
                    rendered[target_w] = buf.getvalue()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise business_error(
            "VALIDATION_ERROR",
            "Ảnh có độ phân giải quá lớn (vượt quá giới hạn giải nén)",
            422,
        ) from exc

    return orig_w, orig_h, rendered


def image_to_dict(img: ProductImage, storage: Optional[StorageBackend] = None) -> dict:
    st = storage or get_storage()
    return {
        "id": img.id,
        "product_id": img.product_id,
        "variant_id": img.variant_id,
        "position": img.position,
        "alt": img.alt,
        "width": img.width,
        "height": img.height,
        "url_320": st.url(f"{img.storage_key}_320.webp"),
        "url_800": st.url(f"{img.storage_key}_800.webp"),
        "url_1600": st.url(f"{img.storage_key}_1600.webp"),
    }


def _sync_product_primary_image(uow: UnitOfWorkProtocol, product: Product, storage: StorageBackend) -> None:
    imgs = uow.products.list_images_by_product_ids([product.id]).get(product.id, [])
    if imgs:
        product.image_url = storage.url(f"{imgs[0].storage_key}_800.webp")


def list_product_images(uow: UnitOfWorkProtocol, product_id: str) -> list[dict]:
    if uow.products.get_by_id(product_id) is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    st = get_storage()
    imgs = uow.products.list_images_by_product_ids([product_id]).get(product_id, [])
    return [image_to_dict(img, st) for img in imgs]


def upload_product_image(
    uow: UnitOfWorkProtocol,
    product_id: str,
    raw_bytes: bytes,
    *,
    variant_id: Optional[str] = None,
    alt: Optional[str] = None,
    actor: Optional[User] = None,
    storage: Optional[StorageBackend] = None,
) -> dict:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    if variant_id:
        variant = uow.variants.get_by_id(variant_id)
        if variant is None or variant.product_id != product.id:
            raise business_error("NOT_FOUND", "Biến thể không thuộc sản phẩm này", 404)

    width, height, rendered = validate_and_render_webp_variants(raw_bytes)
    st = storage or get_storage()
    img_id = str(uuid.uuid4())
    storage_key = f"products/{product.id}/{img_id}"

    for size_w, payload in rendered.items():
        st.put(f"{storage_key}_{size_w}.webp", payload, "image/webp")

    existing = uow.products.list_images_by_product_ids([product.id]).get(product.id, [])
    next_pos = max((i.position for i in existing), default=-1) + 1

    rec = ProductImage(
        id=img_id,
        product_id=product.id,
        variant_id=variant_id or None,
        position=next_pos,
        alt=alt.strip() if alt else None,
        storage_key=storage_key,
        width=width,
        height=height,
    )
    uow.products.add_image(rec)
    uow.flush()
    _sync_product_primary_image(uow, product, st)
    audit(
        uow,
        actor,
        "PRODUCT_IMAGE_UPLOAD",
        ("ProductImage", rec.id),
        None,
        {"product_id": product.id, "variant_id": rec.variant_id, "storage_key": storage_key},
    )
    uow.commit()
    return image_to_dict(rec, st)


def reorder_product_images(
    uow: UnitOfWorkProtocol,
    product_id: str,
    image_ids: list[str],
    *,
    actor: Optional[User] = None,
) -> list[dict]:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    existing = uow.products.list_images_by_product_ids([product.id]).get(product.id, [])
    by_id = {img.id: img for img in existing}
    if len(image_ids) != len(existing) or set(image_ids) != set(by_id.keys()):
        raise business_error("VALIDATION_ERROR", "Danh sách image_ids không khớp với ảnh hiện có", 422)

    before_order = [img.id for img in existing]
    for pos, iid in enumerate(image_ids):
        by_id[iid].position = pos
    uow.flush()

    st = get_storage()
    _sync_product_primary_image(uow, product, st)
    audit(
        uow,
        actor,
        "PRODUCT_IMAGE_REORDER",
        ("Product", product.id),
        {"order": before_order},
        {"order": image_ids},
    )
    uow.commit()
    updated = uow.products.list_images_by_product_ids([product.id]).get(product.id, [])
    return [image_to_dict(img, st) for img in updated]


def update_product_image(
    uow: UnitOfWorkProtocol,
    product_id: str,
    image_id: str,
    *,
    alt: Optional[str] = None,
    variant_id: Optional[str] = None,
    set_variant: bool = False,
    actor: Optional[User] = None,
) -> dict:
    img = uow.products.get_image_by_id(image_id)
    if img is None or img.product_id != product_id:
        raise business_error("NOT_FOUND", "Không tìm thấy ảnh sản phẩm", 404)

    before = {"alt": img.alt, "variant_id": img.variant_id}
    if alt is not None:
        img.alt = alt.strip() or None
    if set_variant:
        if variant_id:
            variant = uow.variants.get_by_id(variant_id)
            if variant is None or variant.product_id != product_id:
                raise business_error("NOT_FOUND", "Biến thể không thuộc sản phẩm này", 404)
            img.variant_id = variant_id
        else:
            img.variant_id = None
    after = {"alt": img.alt, "variant_id": img.variant_id}
    if before != after:
        audit(uow, actor, "PRODUCT_IMAGE_UPDATE", ("ProductImage", img.id), before, after)
    uow.commit()
    return image_to_dict(img)


def delete_product_image(
    uow: UnitOfWorkProtocol,
    product_id: str,
    image_id: str,
    *,
    actor: Optional[User] = None,
) -> None:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    img = uow.products.get_image_by_id(image_id)
    if img is None or img.product_id != product_id:
        raise business_error("NOT_FOUND", "Không tìm thấy ảnh sản phẩm", 404)

    st = get_storage()
    storage_key = img.storage_key
    uow.products.delete_image(img)
    uow.flush()

    remaining = uow.products.list_images_by_product_ids([product.id]).get(product.id, [])
    for pos, rem in enumerate(remaining):
        rem.position = pos
    if remaining:
        product.image_url = st.url(f"{remaining[0].storage_key}_800.webp")
    else:
        media_prefix = st.url("products/").split("products/", 1)[0]
        if product.image_url and (
            product.image_url.startswith("/media/")
            or (media_prefix and product.image_url.startswith(media_prefix))
        ):
            product.image_url = None

    audit(
        uow,
        actor,
        "PRODUCT_IMAGE_DELETE",
        ("ProductImage", image_id),
        {"product_id": product.id, "storage_key": storage_key},
        None,
    )
    uow.commit()

    for size_w in IMAGE_WIDTHS:
        st.delete(f"{storage_key}_{size_w}.webp")
