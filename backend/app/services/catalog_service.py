"""Catalog application service: public + admin categories, products, variants, specs."""
from __future__ import annotations

import json
from typing import List, Optional, Sequence, Union

from app.core.enums import ItemStatus
from app.core.errors import business_error
from app.domain.search import build_product_search_text, slugify_product_name
from app.domain.stock import available_for
from app.integrations.storage import get_storage
from app.models import Category, Product, ProductVariant, SpecDefinition, User
from app.repositories.interfaces import UnitOfWorkProtocol
from app.services.audit_service import audit
from app.services.image_service import IMAGE_WIDTHS, image_to_dict


def _serialize_gallery_urls(value: Optional[Union[str, List[str]]]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, list):
        cleaned = [str(u).strip() for u in value if str(u).strip()]
        return json.dumps(cleaned)
    return value


def _parse_gallery_urls(product: Product) -> list[str]:
    gallery: list[str] = []
    raw_gallery = getattr(product, "gallery_urls", None)
    if raw_gallery:
        try:
            parsed = json.loads(raw_gallery)
            if isinstance(parsed, list):
                gallery = [str(x) for x in parsed]
        except Exception:
            gallery = [u.strip() for u in raw_gallery.split(",") if u.strip()]
    if not gallery and product.image_url:
        gallery = [product.image_url]
    return gallery


def _build_variant_dict(
    variant: ProductVariant,
    avail_map: dict[str, int],
    specs_map: dict[str, list[dict]],
) -> dict:
    return {
        "id": variant.id,
        "product_id": variant.product_id,
        "sku": variant.sku,
        "barcode": getattr(variant, "barcode", None),
        "variant_name": variant.variant_name,
        "price_vnd": variant.price_vnd,
        "low_stock_threshold": getattr(variant, "low_stock_threshold", None),
        "version": int(getattr(variant, "version", 1) or 1),
        "status": variant.status,
        "available_qty": avail_map.get(variant.id, 0),
        "specs": specs_map.get(variant.id, []),
    }


def build_products_out(
    uow: UnitOfWorkProtocol,
    products: Sequence[Product],
    *,
    active_variants_only: bool = True,
) -> list[dict]:
    """Batch-build ProductOut dicts in constant SQL roundtrips (eliminates N+1)."""
    if not products:
        return []
    product_ids = [p.id for p in products]
    variants_by_product = uow.variants.list_by_product_ids(
        product_ids, active_only=active_variants_only
    )
    all_variant_ids = [v.id for vs in variants_by_product.values() for v in vs]
    invs = uow.inventories.readonly_map(all_variant_ids)
    avail_map = {
        vid: available_for(
            invs[vid].on_hand_qty if vid in invs else 0,
            int(invs[vid].held_qty or 0) if vid in invs else 0,
        )
        for vid in all_variant_ids
    }
    specs_map = uow.specs.list_values_joined(all_variant_ids)
    images_map = uow.products.list_images_by_product_ids(product_ids)
    storage = get_storage()

    result: list[dict] = []
    for product in products:
        variants = variants_by_product.get(product.id, [])
        product_images = [image_to_dict(img, storage) for img in images_map.get(product.id, [])]
        primary_image_url = product_images[0]["url_800"] if product_images else product.image_url
        result.append(
            {
                "id": product.id,
                "category_id": product.category_id,
                "name": product.name,
                "slug": getattr(product, "slug", None),
                "brand": product.brand,
                "description": product.description,
                "image_url": primary_image_url,
                "gallery_urls": _parse_gallery_urls(product),
                "images": product_images,
                "version": int(getattr(product, "version", 1) or 1),
                "status": product.status,
                "variants": [_build_variant_dict(v, avail_map, specs_map) for v in variants],
            }
        )
    return result


def build_product_out(
    uow: UnitOfWorkProtocol,
    product: Product,
    *,
    active_only: bool = True,
) -> dict:
    return build_products_out(uow, [product], active_variants_only=active_only)[0]


def build_variant_out(uow: UnitOfWorkProtocol, variant: ProductVariant) -> dict:
    invs = uow.inventories.readonly_map([variant.id])
    inv = invs.get(variant.id)
    on_hand = inv.on_hand_qty if inv is not None else 0
    held_qty = int(inv.held_qty or 0) if inv is not None else 0
    avail_map = {variant.id: available_for(on_hand, held_qty)}
    specs_map = uow.specs.list_values_joined([variant.id])
    return _build_variant_dict(variant, avail_map, specs_map)


# --- Public catalog --------------------------------------------------------
def list_active_categories(uow: UnitOfWorkProtocol) -> list[Category]:
    return list(uow.categories.list_active())


def list_category_specs_public(uow: UnitOfWorkProtocol, category_id: str) -> list[dict]:
    sds = uow.specs.list_definitions_by_category(category_id)
    return [
        {
            "id": sd.id,
            "code": sd.code,
            "name": sd.name,
            "unit": sd.unit,
            "is_filterable": sd.is_filterable,
        }
        for sd in sds
    ]


def list_products(
    uow: UnitOfWorkProtocol,
    *,
    search: Optional[str] = None,
    category_id: Optional[str] = None,
    status: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    spec_filters: Optional[List[str]] = None,
    sort: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    active_only: bool = True,
) -> tuple[list[dict], int]:
    products, total = uow.products.list_filtered(
        search=search,
        category_id=category_id,
        status=status,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        spec_filters=spec_filters,
        sort=sort,
        page=page,
        page_size=page_size,
        active_only=active_only,
    )
    items = build_products_out(uow, products, active_variants_only=active_only)
    return items, total


def get_filtered_facets(
    uow: UnitOfWorkProtocol,
    *,
    search: Optional[str] = None,
    category_id: Optional[str] = None,
    brand: Optional[str] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    spec_filters: Optional[List[str]] = None,
    active_only: bool = True,
) -> dict:
    return uow.products.compute_filtered_facets(
        search=search,
        category_id=category_id,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        spec_filters=spec_filters,
        active_only=active_only,
    )


def get_catalog_facets(uow: UnitOfWorkProtocol, *, category_id: Optional[str] = None) -> dict:
    return uow.products.list_facets(category_id=category_id)


def get_product_detail(uow: UnitOfWorkProtocol, product_id_or_slug: str, *, active_only: bool = True) -> dict:
    product = uow.products.get_by_id(product_id_or_slug)
    if product is None:
        product = uow.products.get_by_slug(product_id_or_slug)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    if active_only and product.status != ItemStatus.ACTIVE.value:
        raise business_error("NOT_FOUND", "Sản phẩm không còn khả dụng", 404)
    return build_product_out(uow, product, active_only=active_only)


def _generate_unique_slug(
    uow: UnitOfWorkProtocol,
    raw_value: str,
    *,
    exclude_product_id: Optional[str] = None,
) -> str:
    base = slugify_product_name(raw_value)[:260]
    candidate = base
    suffix = 2
    while True:
        existing = uow.products.get_by_slug(candidate)
        if existing is None or (exclude_product_id is not None and existing.id == exclude_product_id):
            return candidate
        suffix_str = f"-{suffix}"
        candidate = f"{base[: 260 - len(suffix_str)]}{suffix_str}"
        suffix += 1


def list_sitemap_data(uow: UnitOfWorkProtocol) -> tuple[list[Category], list[Product]]:
    categories = list(uow.categories.list_active())
    products = list(uow.products.list_all_active())
    return categories, products


# --- Admin catalog management ----------------------------------------------
def list_categories_paginated(
    uow: UnitOfWorkProtocol, *, page: int = 1, page_size: int = 20,
    search: Optional[str] = None, status: Optional[str] = None,
) -> tuple[list[Category], int]:
    items, total = uow.categories.list_paginated(page=page, page_size=page_size, search=search, status=status)
    return list(items), total


def create_category(
    uow: UnitOfWorkProtocol,
    *,
    name: str,
    description: Optional[str],
    status: str,
) -> Category:
    name_clean = name.strip()
    if uow.categories.get_by_name(name_clean) is not None:
        raise business_error("CONFLICT", "Tên danh mục đã tồn tại", 409)
    cat = Category(name=name_clean, description=description, status=status)
    uow.categories.add(cat)
    uow.commit()
    return cat


def update_category(
    uow: UnitOfWorkProtocol,
    category_id: str,
    *,
    name: Optional[str] = None,
    description: Optional[str] = None,
    status: Optional[str] = None,
) -> Category:
    cat = uow.categories.get_by_id(category_id)
    if cat is None:
        raise business_error("NOT_FOUND", "Không tìm thấy danh mục", 404)
    if name is not None:
        name_clean = name.strip()
        existing = uow.categories.get_by_name(name_clean)
        if existing is not None and existing.id != cat.id:
            raise business_error("CONFLICT", "Tên danh mục đã tồn tại", 409)
        cat.name = name_clean
    if description is not None:
        cat.description = description
    if status is not None:
        cat.status = status
    uow.flush()
    if name is not None:
        uow.products.refresh_search_text_for_category(cat.id)
    uow.commit()
    return cat


def _ensure_variants_deletable(
    uow: UnitOfWorkProtocol,
    variants: Sequence[ProductVariant],
    *,
    entity_label: str,
    error_code: str,
) -> None:
    variant_ids = [v.id for v in variants]
    if not variant_ids:
        return
    if uow.variants.has_historical_references(variant_ids):
        raise business_error(
            error_code,
            f"{entity_label} đã phát sinh đơn hàng, phiếu nhập hoặc biến động kho nên không thể xóa; hãy chuyển sang Ngừng bán.",
            409,
        )
    invs = uow.inventories.readonly_map(variant_ids)
    for v in variants:
        inv = invs.get(v.id)
        if inv is not None and (int(inv.on_hand_qty or 0) > 0 or int(inv.held_qty or 0) > 0):
            raise business_error(
                error_code,
                f"{entity_label} vẫn còn tồn kho hoặc đang giữ hàng ({v.sku}), không thể xóa.",
                409,
            )


def delete_category(
    uow: UnitOfWorkProtocol,
    category_id: str,
    *,
    actor: Optional[User] = None,
) -> None:
    cat = uow.categories.get_by_id(category_id)
    if cat is None:
        raise business_error("NOT_FOUND", "Không tìm thấy danh mục", 404)
    if uow.categories.count_products(category_id) > 0:
        raise business_error(
            "CATEGORY_IN_USE",
            "Danh mục đang có sản phẩm nên không thể xóa; bạn có thể chuyển sang Ngừng hoạt động.",
            409,
        )
    cat_name = cat.name
    uow.specs.delete_definitions_by_category(category_id)
    uow.categories.delete(cat)
    audit(uow, actor, "CATEGORY_DELETE", ("Category", category_id), {"name": cat_name}, None)
    uow.commit()


def delete_product(
    uow: UnitOfWorkProtocol,
    product_id: str,
    *,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> None:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    current_version = int(getattr(product, "version", 1) or 1)
    if expected_version is not None and expected_version != current_version:
        raise business_error(
            "VERSION_CONFLICT",
            "Dữ liệu sản phẩm đã bị thay đổi bởi phiên khác",
            409,
            {"expected_version": expected_version, "current_version": current_version},
        )
    variants = uow.variants.list_by_product_ids([product_id], active_only=False).get(product_id, [])
    _ensure_variants_deletable(
        uow, variants, entity_label="Sản phẩm", error_code="PRODUCT_IN_USE"
    )
    imgs = uow.products.list_images_by_product_ids([product_id]).get(product_id, [])
    storage_keys = [img.storage_key for img in imgs]
    for v in variants:
        uow.variants.delete(v)
    uow.flush()
    before = {"name": product.name, "slug": getattr(product, "slug", None)}
    uow.products.delete(product)
    audit(uow, actor, "PRODUCT_DELETE", ("Product", product_id), before, None)
    uow.commit()
    st = get_storage()
    for key in storage_keys:
        for size_w in IMAGE_WIDTHS:
            st.delete(f"{key}_{size_w}.webp")


def delete_variant(
    uow: UnitOfWorkProtocol,
    variant_id: str,
    *,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> None:
    variant = uow.variants.get_by_id(variant_id)
    if variant is None:
        raise business_error("NOT_FOUND", "Không tìm thấy biến thể", 404)
    current_version = int(getattr(variant, "version", 1) or 1)
    if expected_version is not None and expected_version != current_version:
        raise business_error(
            "VERSION_CONFLICT",
            "Dữ liệu biến thể đã bị thay đổi bởi phiên khác",
            409,
            {"expected_version": expected_version, "current_version": current_version},
        )
    _ensure_variants_deletable(
        uow, [variant], entity_label="Biến thể", error_code="VARIANT_IN_USE"
    )
    product_id = variant.product_id
    sku = variant.sku
    uow.variants.delete(variant)
    uow.flush()
    uow.products.refresh_search_text(product_id)
    audit(
        uow,
        actor,
        "VARIANT_DELETE",
        ("ProductVariant", variant_id),
        {"product_id": product_id, "sku": sku},
        None,
    )
    uow.commit()


def delete_spec_definition(
    uow: UnitOfWorkProtocol,
    spec_def_id: str,
    *,
    actor: Optional[User] = None,
) -> None:
    sd = uow.specs.get_definition_by_id(spec_def_id)
    if sd is None:
        raise business_error("NOT_FOUND", "Định nghĩa thông số không tồn tại", 404)
    category_id = sd.category_id
    before = {"category_id": category_id, "code": sd.code, "name": sd.name}
    uow.specs.delete_definition(sd)
    uow.flush()
    uow.products.refresh_search_text_for_category(category_id)
    audit(uow, actor, "SPEC_DEF_DELETE", ("SpecDefinition", spec_def_id), before, None)
    uow.commit()


def create_product(
    uow: UnitOfWorkProtocol,
    *,
    category_id: str,
    name: str,
    slug: Optional[str] = None,
    brand: Optional[str],
    description: Optional[str],
    image_url: Optional[str],
    gallery_urls: Optional[Union[str, List[str]]],
    status: str,
) -> dict:
    cat = uow.categories.get_by_id(category_id)
    if cat is None:
        raise business_error("NOT_FOUND", "Danh mục không tồn tại", 404)
    slug_source = slug.strip() if slug and slug.strip() else name.strip()
    unique_slug = _generate_unique_slug(uow, slug_source)
    product = Product(
        category_id=category_id,
        name=name.strip(),
        slug=unique_slug,
        brand=brand,
        description=description,
        image_url=image_url,
        gallery_urls=_serialize_gallery_urls(gallery_urls),
        search_text=build_product_search_text(
            name=name.strip(),
            brand=brand,
            category_name=cat.name,
        ),
        version=1,
        status=status,
    )
    uow.products.add(product)
    uow.commit()
    return build_product_out(uow, product, active_only=False)


def update_product(
    uow: UnitOfWorkProtocol,
    product_id: str,
    *,
    category_id: Optional[str] = None,
    name: Optional[str] = None,
    slug: Optional[str] = None,
    brand: Optional[str] = None,
    description: Optional[str] = None,
    image_url: Optional[str] = None,
    gallery_urls: Optional[Union[str, List[str]]] = None,
    status: Optional[str] = None,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> dict:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    current_version = int(getattr(product, "version", 1) or 1)
    if expected_version is not None and expected_version != current_version:
        raise business_error(
            "VERSION_CONFLICT",
            "Dữ liệu sản phẩm đã bị thay đổi bởi phiên khác",
            409,
            {"expected_version": expected_version, "current_version": current_version},
        )
    before = {
        "category_id": product.category_id,
        "name": product.name,
        "status": product.status,
    }
    if category_id is not None:
        if uow.categories.get_by_id(category_id) is None:
            raise business_error("NOT_FOUND", "Danh mục không tồn tại", 404)
        product.category_id = category_id
    if name is not None:
        product.name = name.strip()
    if slug is not None and slug.strip():
        product.slug = _generate_unique_slug(uow, slug.strip(), exclude_product_id=product.id)
    elif not getattr(product, "slug", None):
        product.slug = _generate_unique_slug(uow, product.name, exclude_product_id=product.id)
    if brand is not None:
        product.brand = brand
    if description is not None:
        product.description = description
    if image_url is not None:
        product.image_url = image_url
    if gallery_urls is not None:
        product.gallery_urls = _serialize_gallery_urls(gallery_urls)
    if status is not None:
        product.status = status
    product.version = current_version + 1
    after = {
        "category_id": product.category_id,
        "name": product.name,
        "status": product.status,
    }
    if before != after:
        audit(uow, actor, "PRODUCT_UPDATE", ("Product", product.id), before, after)
    uow.flush()
    uow.products.refresh_search_text(product.id)
    uow.commit()
    return build_product_out(uow, product, active_only=False)


def create_variant(
    uow: UnitOfWorkProtocol,
    product_id: str,
    *,
    sku: str,
    variant_name: str,
    price_vnd: int,
    status: str,
    barcode: Optional[str] = None,
    low_stock_threshold: Optional[int] = None,
) -> dict:
    product = uow.products.get_by_id(product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    sku_clean = sku.strip()
    if uow.variants.get_by_sku(sku_clean) is not None:
        raise business_error("CONFLICT", "SKU đã tồn tại", 409)
    barcode_clean = barcode.strip() if barcode and barcode.strip() else None
    if barcode_clean is not None and uow.variants.get_by_barcode(barcode_clean) is not None:
        raise business_error("CONFLICT", "Barcode đã tồn tại", 409)
    variant = ProductVariant(
        product_id=product.id,
        sku=sku_clean,
        barcode=barcode_clean,
        variant_name=variant_name.strip(),
        price_vnd=price_vnd,
        low_stock_threshold=low_stock_threshold,
        version=1,
        status=status,
    )
    uow.variants.add(variant)
    uow.flush()
    uow.inventories.ensure_row(variant.id)
    uow.products.refresh_search_text(product.id)
    uow.commit()
    return build_variant_out(uow, variant)


def update_variant(
    uow: UnitOfWorkProtocol,
    variant_id: str,
    *,
    sku: Optional[str] = None,
    barcode: Optional[str] = None,
    variant_name: Optional[str] = None,
    price_vnd: Optional[int] = None,
    low_stock_threshold: Optional[int] = None,
    status: Optional[str] = None,
    expected_version: Optional[int] = None,
    actor: Optional[User] = None,
) -> dict:
    variant = uow.variants.get_by_id(variant_id)
    if variant is None:
        raise business_error("NOT_FOUND", "Không tìm thấy biến thể", 404)
    current_version = int(getattr(variant, "version", 1) or 1)
    if expected_version is not None and expected_version != current_version:
        raise business_error(
            "VERSION_CONFLICT",
            "Dữ liệu biến thể đã bị thay đổi bởi phiên khác",
            409,
            {"expected_version": expected_version, "current_version": current_version},
        )
    before = {"sku": variant.sku, "price_vnd": variant.price_vnd, "status": variant.status}
    if sku is not None:
        sku_clean = sku.strip()
        existing = uow.variants.get_by_sku(sku_clean)
        if existing is not None and existing.id != variant.id:
            raise business_error("CONFLICT", "SKU đã tồn tại", 409)
        variant.sku = sku_clean
    if barcode is not None:
        barcode_clean = barcode.strip() if barcode.strip() else None
        if barcode_clean is not None:
            existing_bc = uow.variants.get_by_barcode(barcode_clean)
            if existing_bc is not None and existing_bc.id != variant.id:
                raise business_error("CONFLICT", "Barcode đã tồn tại", 409)
        variant.barcode = barcode_clean
    if variant_name is not None:
        variant.variant_name = variant_name.strip()
    if price_vnd is not None:
        variant.price_vnd = price_vnd
    if low_stock_threshold is not None:
        variant.low_stock_threshold = low_stock_threshold
    if status is not None:
        variant.status = status
    variant.version = current_version + 1
    after = {"sku": variant.sku, "price_vnd": variant.price_vnd, "status": variant.status}
    if before != after:
        audit(uow, actor, "VARIANT_UPDATE", ("ProductVariant", variant.id), before, after)
    uow.flush()
    uow.products.refresh_search_text(variant.product_id)
    uow.commit()
    return build_variant_out(uow, variant)


def list_spec_definitions(uow: UnitOfWorkProtocol, category_id: str) -> list[SpecDefinition]:
    return list(uow.specs.list_definitions_by_category(category_id))


def create_spec_definition(
    uow: UnitOfWorkProtocol,
    category_id: str,
    *,
    code: str,
    name: str,
    unit: Optional[str],
    is_filterable: bool,
) -> SpecDefinition:
    if uow.categories.get_by_id(category_id) is None:
        raise business_error("NOT_FOUND", "Danh mục không tồn tại", 404)
    code_clean = code.strip()
    if uow.specs.get_definition_by_code(category_id, code_clean) is not None:
        raise business_error("CONFLICT", "Mã thông số đã tồn tại trong danh mục", 409)
    sd = SpecDefinition(
        category_id=category_id,
        code=code_clean,
        name=name.strip(),
        unit=unit,
        is_filterable=is_filterable,
    )
    uow.specs.add_definition(sd)
    uow.commit()
    return sd


def update_spec_definition(
    uow: UnitOfWorkProtocol,
    spec_def_id: str,
    *,
    code: Optional[str] = None,
    name: Optional[str] = None,
    unit: Optional[str] = None,
    is_filterable: Optional[bool] = None,
) -> SpecDefinition:
    sd = uow.specs.get_definition_by_id(spec_def_id)
    if sd is None:
        raise business_error("NOT_FOUND", "Định nghĩa thông số không tồn tại", 404)
    if code is not None:
        code_clean = code.strip()
        existing = uow.specs.get_definition_by_code(sd.category_id, code_clean)
        if existing is not None and existing.id != sd.id:
            raise business_error("CONFLICT", "Mã thông số đã tồn tại trong danh mục", 409)
        sd.code = code_clean
    if name is not None:
        sd.name = name.strip()
    if unit is not None:
        sd.unit = unit
    if is_filterable is not None:
        sd.is_filterable = is_filterable
    uow.commit()
    return sd


def upsert_variant_specs(
    uow: UnitOfWorkProtocol,
    variant_id: str,
    specs: List[dict],
) -> dict:
    variant = uow.variants.get_by_id(variant_id)
    if variant is None:
        raise business_error("NOT_FOUND", "Biến thể không tồn tại", 404)
    product = uow.products.get_by_id(variant.product_id)
    if product is None:
        raise business_error("NOT_FOUND", "Không tìm thấy sản phẩm", 404)
    allowed_def_ids = {sd.id for sd in uow.specs.list_definitions_by_category(product.category_id)}
    by_def: dict[str, str] = {}
    for item in specs:
        def_id = item["definition_id"]
        if def_id not in allowed_def_ids:
            raise business_error("VALIDATION_ERROR", "Thông số không thuộc danh mục của sản phẩm", 422)
        by_def[def_id] = item["value_text"]
    uow.specs.upsert_variant_values(variant.id, by_def)
    uow.flush()
    uow.products.refresh_search_text(product.id)
    uow.commit()
    return build_variant_out(uow, variant)
