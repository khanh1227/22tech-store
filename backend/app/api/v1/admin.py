"""Admin catalog / user / RBAC / shipping / inventory / report endpoints (docs/05 §7, P3.1/P3.2)."""
from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, Header, Query, Response, UploadFile, status

from app.core.auth import CurrentUser
from app.core.enums import ItemStatus, Role
from app.core.errors import business_error
from app.core.rbac import require_permission, require_roles
from app.repositories.uow import UoW
from app.schemas import (
    AdjustmentInput,
    AdminUserInput,
    AdminUserPatch,
    AuditEventOut,
    CategoryInput,
    CategoryOut,
    CategoryPatch,
    ErrorLogOut,
    InventoryItemOut,
    PageOut,
    PaymentReviewItem,
    PaymentReviewResolveRequest,
    ProductImageOut,
    ProductImagePatch,
    ProductImageReorderInput,
    ProductInput,
    ProductOut,
    ProductPatch,
    RbacOverviewOut,
    RevenueReport,
    ShippingRuleInput,
    ShippingRuleOut,
    ShippingRulePatch,
    SpecDefinitionInput,
    SpecDefinitionOut,
    SpecDefinitionPatch,
    SpecValueInput,
    StockAdjustmentOut,
    TopProductsReport,
    UserOut,
    VariantInput,
    VariantOut,
    VariantPatch,
)
from app.services import (
    admin_service,
    auth_service,
    catalog_service,
    image_service,
    inventory_service,
    payment_service,
    shipping_service,
)

router = APIRouter()
_admin_only = [Depends(require_roles(Role.ADMIN))]


# --- Categories (ADMIN only) ----------------------------------------------
@router.get("/admin/categories", response_model=PageOut[CategoryOut], dependencies=_admin_only)
def admin_list_categories(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: Optional[str] = Query(default=None, max_length=150),
    status_filter: Optional[ItemStatus] = Query(default=None, alias="status"),
):
    items, total = catalog_service.list_categories_paginated(
        uow, page=page, page_size=page_size, search=search,
        status=status_filter.value if status_filter else None,
    )
    return PageOut[CategoryOut](
        items=[CategoryOut.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_category(payload: CategoryInput, uow: UoW):
    return catalog_service.create_category(
        uow,
        name=payload.name,
        description=payload.description,
        status=payload.status.value,
    )


@router.patch("/admin/categories/{category_id}", response_model=CategoryOut, dependencies=_admin_only)
def admin_update_category(category_id: str, payload: CategoryPatch, uow: UoW):
    return catalog_service.update_category(
        uow,
        category_id,
        name=payload.name,
        description=payload.description,
        status=payload.status.value if payload.status is not None else None,
    )


@router.delete(
    "/admin/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_category(category_id: str, user: CurrentUser, uow: UoW):
    catalog_service.delete_category(uow, category_id, actor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Products & Variants (ADMIN only) -------------------------------------
@router.get("/admin/products", response_model=PageOut[ProductOut], dependencies=_admin_only)
def admin_list_products(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    search: Optional[str] = Query(default=None, max_length=150),
    category_id: Optional[str] = Query(default=None, max_length=36),
    status_filter: Optional[ItemStatus] = Query(default=None, alias="status"),
):
    items, total = catalog_service.list_products(
        uow, page=page, page_size=page_size, active_only=False, search=search, category_id=category_id,
        status=status_filter.value if status_filter else None,
    )
    return PageOut[ProductOut](
        items=[ProductOut.model_validate(d) for d in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/products/{product_id}", response_model=ProductOut, dependencies=_admin_only)
def admin_product_detail(product_id: str, uow: UoW):
    return catalog_service.get_product_detail(uow, product_id, active_only=False)


@router.post(
    "/admin/products",
    response_model=ProductOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_product(payload: ProductInput, uow: UoW):
    detail = catalog_service.create_product(
        uow,
        category_id=payload.category_id,
        name=payload.name,
        slug=payload.slug,
        brand=payload.brand,
        description=payload.description,
        image_url=payload.image_url,
        gallery_urls=payload.gallery_urls,
        status=payload.status.value,
    )
    return ProductOut.model_validate(detail)


def _resolve_expected_version(body_version: Optional[int], if_match: Optional[str]) -> Optional[int]:
    header_version: Optional[int] = None
    if if_match is not None and if_match.strip():
        raw = if_match.strip()
        if raw.startswith("W/"):
            raw = raw[2:].strip()
        raw = raw.strip('"').strip()
        try:
            header_version = int(raw)
        except ValueError as exc:
            raise business_error("VALIDATION_ERROR", "If-Match header không hợp lệ", 422) from exc
        if header_version < 1:
            raise business_error("VALIDATION_ERROR", "If-Match header không hợp lệ", 422)
    if body_version is not None and header_version is not None and body_version != header_version:
        raise business_error(
            "VERSION_CONFLICT",
            "Phiên bản trong body và If-Match không khớp",
            409,
            {"expected_version": body_version, "if_match": header_version},
        )
    return header_version if header_version is not None else body_version


@router.patch("/admin/products/{product_id}", response_model=ProductOut, dependencies=_admin_only)
def admin_update_product(
    product_id: str,
    payload: ProductPatch,
    user: CurrentUser,
    uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(payload.version, if_match)
    detail = catalog_service.update_product(
        uow,
        product_id,
        category_id=payload.category_id,
        name=payload.name,
        slug=payload.slug,
        brand=payload.brand,
        description=payload.description,
        image_url=payload.image_url,
        gallery_urls=payload.gallery_urls,
        status=payload.status.value if payload.status is not None else None,
        expected_version=expected_version,
        actor=user,
    )
    return ProductOut.model_validate(detail)


@router.delete(
    "/admin/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_product(
    product_id: str,
    user: CurrentUser,
    uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(None, if_match)
    catalog_service.delete_product(
        uow, product_id, expected_version=expected_version, actor=user
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/admin/products/{product_id}/variants",
    response_model=VariantOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_variant(product_id: str, payload: VariantInput, uow: UoW):
    detail = catalog_service.create_variant(
        uow,
        product_id,
        sku=payload.sku,
        barcode=payload.barcode,
        variant_name=payload.variant_name,
        price_vnd=payload.price_vnd,
        low_stock_threshold=payload.low_stock_threshold,
        status=payload.status.value,
    )
    return VariantOut.model_validate(detail)


@router.patch("/admin/variants/{variant_id}", response_model=VariantOut, dependencies=_admin_only)
def admin_update_variant(
    variant_id: str,
    payload: VariantPatch,
    user: CurrentUser,
    uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(payload.version, if_match)
    detail = catalog_service.update_variant(
        uow,
        variant_id,
        sku=payload.sku,
        barcode=payload.barcode,
        variant_name=payload.variant_name,
        price_vnd=payload.price_vnd,
        low_stock_threshold=payload.low_stock_threshold,
        status=payload.status.value if payload.status is not None else None,
        expected_version=expected_version,
        actor=user,
    )
    return VariantOut.model_validate(detail)


@router.delete(
    "/admin/variants/{variant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_variant(
    variant_id: str,
    user: CurrentUser,
    uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(None, if_match)
    catalog_service.delete_variant(
        uow, variant_id, expected_version=expected_version, actor=user
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Spec definitions (ADMIN only) ----------------------------------------
@router.get(
    "/admin/categories/{category_id}/spec-definitions",
    response_model=List[SpecDefinitionOut],
    dependencies=_admin_only,
)
def admin_spec_definitions(category_id: str, uow: UoW):
    sds = catalog_service.list_spec_definitions(uow, category_id)
    return [SpecDefinitionOut.model_validate(s) for s in sds]


@router.post(
    "/admin/categories/{category_id}/spec-definitions",
    response_model=SpecDefinitionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_spec_definition(
    category_id: str, payload: SpecDefinitionInput, uow: UoW
):
    return catalog_service.create_spec_definition(
        uow,
        category_id,
        code=payload.code,
        name=payload.name,
        unit=payload.unit,
        is_filterable=payload.is_filterable,
    )


@router.patch(
    "/admin/spec-definitions/{spec_def_id}",
    response_model=SpecDefinitionOut,
    dependencies=_admin_only,
)
def admin_update_spec_definition(
    spec_def_id: str, payload: SpecDefinitionPatch, uow: UoW
):
    return catalog_service.update_spec_definition(
        uow,
        spec_def_id,
        code=payload.code,
        name=payload.name,
        unit=payload.unit,
        is_filterable=payload.is_filterable,
    )


@router.delete(
    "/admin/spec-definitions/{spec_def_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_spec_definition(spec_def_id: str, user: CurrentUser, uow: UoW):
    catalog_service.delete_spec_definition(uow, spec_def_id, actor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/admin/variants/{variant_id}/spec-values",
    response_model=VariantOut,
    dependencies=_admin_only,
)
def admin_upsert_variant_specs(
    variant_id: str, payload: List[SpecValueInput], uow: UoW
):
    detail = catalog_service.upsert_variant_specs(
        uow,
        variant_id,
        [{"definition_id": s.definition_id, "value_text": s.value_text} for s in payload],
    )
    return VariantOut.model_validate(detail)


# --- Product Images (ADMIN only) ------------------------------------------
@router.get(
    "/admin/products/{product_id}/images",
    response_model=List[ProductImageOut],
    dependencies=_admin_only,
)
def admin_list_product_images(product_id: str, uow: UoW):
    items = image_service.list_product_images(uow, product_id)
    return [ProductImageOut.model_validate(i) for i in items]


async def _read_bounded_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Read at most `max_bytes` bytes from an uploaded file in bounded chunks."""
    chunks: list[bytes] = []
    total = 0
    while total < max_bytes:
        chunk = await file.read(min(65536, max_bytes - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


@router.post(
    "/admin/products/{product_id}/images",
    response_model=ProductImageOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
async def admin_upload_product_image(
    product_id: str,
    user: CurrentUser,
    uow: UoW,
    file: UploadFile = File(...),
    variant_id: Optional[str] = Form(default=None),
    alt: Optional[str] = Form(default=None),
):
    raw_bytes = await _read_bounded_upload(file, image_service.MAX_IMAGE_BYTES + 1)
    item = image_service.upload_product_image(
        uow,
        product_id,
        raw_bytes,
        variant_id=variant_id,
        alt=alt,
        actor=user,
    )
    return ProductImageOut.model_validate(item)


@router.put(
    "/admin/products/{product_id}/images/reorder",
    response_model=List[ProductImageOut],
    dependencies=_admin_only,
)
def admin_reorder_product_images(
    product_id: str,
    payload: ProductImageReorderInput,
    user: CurrentUser,
    uow: UoW,
):
    items = image_service.reorder_product_images(uow, product_id, payload.image_ids, actor=user)
    return [ProductImageOut.model_validate(i) for i in items]


@router.patch(
    "/admin/products/{product_id}/images/{image_id}",
    response_model=ProductImageOut,
    dependencies=_admin_only,
)
def admin_update_product_image(
    product_id: str,
    image_id: str,
    payload: ProductImagePatch,
    user: CurrentUser,
    uow: UoW,
):
    fields = payload.model_fields_set
    item = image_service.update_product_image(
        uow,
        product_id,
        image_id,
        alt=payload.alt,
        variant_id=payload.variant_id,
        set_variant="variant_id" in fields,
        actor=user,
    )
    return ProductImageOut.model_validate(item)


@router.delete(
    "/admin/products/{product_id}/images/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_product_image(product_id: str, image_id: str, user: CurrentUser, uow: UoW):
    image_service.delete_product_image(uow, product_id, image_id, actor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Users & RBAC Roles (ADMIN only) --------------------------------------
@router.get("/admin/roles", response_model=RbacOverviewOut, dependencies=_admin_only)
def admin_list_roles(uow: UoW):
    return RbacOverviewOut.model_validate(admin_service.list_roles_and_permissions(uow))


@router.get("/admin/users", response_model=PageOut[UserOut], dependencies=_admin_only)
def admin_list_users(
    uow: UoW,
    role: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None, max_length=150),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = admin_service.list_users(
        uow, role=role, status=status_filter, search=search, page=page, page_size=page_size
    )
    return PageOut[UserOut](
        items=[UserOut.model_validate(auth_service.build_user_out_dict(uow, u)) for u in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_user(payload: AdminUserInput, user: CurrentUser, uow: UoW):
    created = admin_service.create_user(
        uow,
        full_name=payload.full_name,
        email=payload.email,
        password=payload.password,
        role=payload.role,
        phone=payload.phone,
        staff_role_id=payload.staff_role_id,
        actor=user,
    )
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, created))


@router.patch("/admin/users/{user_id}", response_model=UserOut, dependencies=_admin_only)
def admin_update_user(user_id: str, payload: AdminUserPatch, user: CurrentUser, uow: UoW):
    fields = payload.model_fields_set
    updated = admin_service.update_user(
        uow,
        user_id,
        full_name=payload.full_name,
        phone=payload.phone,
        status=payload.status,
        staff_role_id=payload.staff_role_id,
        set_staff_role_id="staff_role_id" in fields,
        actor=user,
    )
    return UserOut.model_validate(auth_service.build_user_out_dict(uow, updated))


# --- Shipping Rules (ADMIN only) ------------------------------------------
@router.get("/admin/shipping-rules", response_model=PageOut[ShippingRuleOut], dependencies=_admin_only)
def admin_list_shipping_rules(
    uow: UoW,
    active_only: Optional[bool] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    items, total = shipping_service.list_shipping_rules(
        uow, active_only=active_only, page=page, page_size=page_size
    )
    return PageOut[ShippingRuleOut](
        items=[ShippingRuleOut.model_validate(r) for r in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/shipping-rules/{rule_id}", response_model=ShippingRuleOut, dependencies=_admin_only)
def admin_get_shipping_rule(rule_id: str, uow: UoW):
    rule = uow.shipping_rules.get_by_id(rule_id)
    if rule is None:
        raise business_error("NOT_FOUND", "Không tìm thấy quy tắc vận chuyển", 404)
    return ShippingRuleOut.model_validate(rule)


@router.post(
    "/admin/shipping-rules",
    response_model=ShippingRuleOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=_admin_only,
)
def admin_create_shipping_rule(payload: ShippingRuleInput, user: CurrentUser, uow: UoW):
    rule = shipping_service.create_shipping_rule(
        uow,
        name=payload.name,
        province_code=payload.province_code,
        base_fee_vnd=payload.base_fee_vnd,
        free_threshold_vnd=payload.free_threshold_vnd,
        per_item_fee_vnd=payload.per_item_fee_vnd,
        active=payload.active,
        priority=payload.priority,
        actor=user,
    )
    return ShippingRuleOut.model_validate(rule)


@router.patch(
    "/admin/shipping-rules/{rule_id}",
    response_model=ShippingRuleOut,
    dependencies=_admin_only,
)
def admin_update_shipping_rule(
    rule_id: str,
    payload: ShippingRulePatch,
    user: CurrentUser,
    uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(payload.version, if_match)
    fields = payload.model_fields_set
    rule = shipping_service.update_shipping_rule(
        uow,
        rule_id,
        name=payload.name,
        province_code=payload.province_code,
        set_province_code="province_code" in fields,
        base_fee_vnd=payload.base_fee_vnd,
        free_threshold_vnd=payload.free_threshold_vnd,
        set_free_threshold="free_threshold_vnd" in fields,
        per_item_fee_vnd=payload.per_item_fee_vnd,
        active=payload.active,
        priority=payload.priority,
        expected_version=expected_version,
        actor=user,
    )
    return ShippingRuleOut.model_validate(rule)


@router.delete(
    "/admin/shipping-rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_admin_only,
)
def admin_delete_shipping_rule(
    rule_id: str, user: CurrentUser, uow: UoW,
    if_match: Optional[str] = Header(default=None, alias="If-Match"),
):
    expected_version = _resolve_expected_version(None, if_match)
    shipping_service.delete_shipping_rule(uow, rule_id, expected_version=expected_version, actor=user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Inventory adjustments (permission: inventory.adjust) & reconcile (ADMIN) ---
@router.post(
    "/admin/inventory/{variant_id}/adjustments",
    response_model=StockAdjustmentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("inventory.adjust"))],
)
def admin_adjust_stock(variant_id: str, payload: AdjustmentInput, user: CurrentUser, uow: UoW):
    return inventory_service.adjust_stock(
        uow, user, variant_id, payload.quantity_delta, payload.reason
    )


@router.get(
    "/admin/inventory/adjustments",
    response_model=PageOut[StockAdjustmentOut],
    dependencies=[Depends(require_permission("inventory.adjust"))],
)
def admin_list_adjustments(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = inventory_service.list_adjustments(uow, page, page_size)
    return PageOut[StockAdjustmentOut](
        items=[StockAdjustmentOut.model_validate(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/admin/inventory/reconcile", dependencies=_admin_only)
def admin_reconcile_inventory(user: CurrentUser, uow: UoW):
    drifts = inventory_service.reconcile_inventory(uow, actor=user)
    return {"drift_count": len(drifts), "drifts": drifts}


# --- Reports (permission: reports.view) -----------------------------------
@router.get(
    "/admin/reports/revenue",
    response_model=RevenueReport,
    dependencies=[Depends(require_permission("reports.view"))],
)
def admin_revenue(
    uow: UoW,
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    from_: Optional[str] = Query(default=None, alias="from"),
    to_: Optional[str] = Query(default=None, alias="to"),
    source: Optional[str] = Query(default=None, pattern="^(ONLINE|COUNTER)$"),
    export_format: Optional[str] = Query(default=None, alias="format", pattern="^(json|csv|xlsx)$"),
):
    effective_from = from_date or from_
    effective_to = to_date or to_
    rep = inventory_service.revenue_report(uow, effective_from, effective_to, source=source)
    breakdown = rep.pop("breakdown", [])
    if export_format == "csv":
        headers = ["Ngày", "Kênh", "Số đơn", "Doanh thu (VND)"]
        rows = [[r["date"], r["source"], r["orders_count"], r["revenue_vnd"]] for r in breakdown]
        return Response(
            content=inventory_service.render_csv_with_bom(headers, rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="revenue-report.csv"'},
        )
    if export_format == "xlsx":
        headers = ["Ngày", "Kênh", "Số đơn", "Doanh thu (VND)"]
        rows = [[r["date"], r["source"], r["orders_count"], r["revenue_vnd"]] for r in breakdown]
        return Response(
            content=inventory_service.render_xlsx_bytes("Doanh thu", headers, rows),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="revenue-report.xlsx"'},
        )
    return rep


@router.get(
    "/admin/reports/top-products",
    response_model=TopProductsReport,
    dependencies=[Depends(require_permission("reports.view"))],
)
def admin_top_products(
    uow: UoW,
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    from_: Optional[str] = Query(default=None, alias="from"),
    to_: Optional[str] = Query(default=None, alias="to"),
    source: Optional[str] = Query(default=None, pattern="^(ONLINE|COUNTER)$"),
    sort_by: str = Query(default="qty", pattern="^(qty|revenue)$"),
    limit: int = Query(default=10, ge=1, le=100),
    export_format: Optional[str] = Query(default=None, alias="format", pattern="^(json|csv|xlsx)$"),
):
    effective_from = from_date or from_
    effective_to = to_date or to_
    rep = inventory_service.top_products_report(
        uow,
        effective_from,
        effective_to,
        source=source,
        sort_by=sort_by,
        limit=limit,
    )
    items = rep["items"]
    if export_format == "csv":
        headers = ["SKU", "Sản phẩm", "Biến thể", "Số lượng bán", "Doanh thu (VND)"]
        rows = [
            [it["sku"], it["product_name"], it["variant_name"], it["qty_sold"], it["revenue_vnd"]]
            for it in items
        ]
        return Response(
            content=inventory_service.render_csv_with_bom(headers, rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="top-products.csv"'},
        )
    if export_format == "xlsx":
        headers = ["SKU", "Sản phẩm", "Biến thể", "Số lượng bán", "Doanh thu (VND)"]
        rows = [
            [it["sku"], it["product_name"], it["variant_name"], it["qty_sold"], it["revenue_vnd"]]
            for it in items
        ]
        return Response(
            content=inventory_service.render_xlsx_bytes("Top san pham", headers, rows),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="top-products.xlsx"'},
        )
    return rep


@router.get(
    "/admin/reports/inventory",
    response_model=PageOut[InventoryItemOut],
    dependencies=[Depends(require_permission("reports.view"))],
)
def admin_inventory_report(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    sort_by: Optional[Literal["on_hand_qty", "held_qty", "available_qty"]] = Query(default=None),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
):
    items, total = inventory_service.inventory_items(
        uow,
        page,
        page_size,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return PageOut[InventoryItemOut](
        items=[InventoryItemOut(**i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
    )


# --- Error logs (ADMIN only) ----------------------------------------------
@router.get("/admin/error-logs", response_model=PageOut[ErrorLogOut], dependencies=_admin_only)
def admin_error_logs(
    uow: UoW,
    level: Optional[str] = Query(default=None),
    error_code: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = admin_service.list_error_logs(
        uow, level=level, error_code=error_code, page=page, page_size=page_size
    )
    return PageOut[ErrorLogOut](
        items=[ErrorLogOut.model_validate(entry) for entry in items],
        total=total,
        page=page,
        page_size=page_size,
    )


# --- Payment Review Queue (permission: payments.review) -------------------
@router.get(
    "/admin/payments/review",
    response_model=PageOut[PaymentReviewItem],
    dependencies=[Depends(require_permission("payments.review"))],
)
def admin_list_payment_reviews(
    uow: UoW,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    items, total = payment_service.list_review_payments(uow, page=page, page_size=page_size)
    return PageOut[PaymentReviewItem](
        items=[PaymentReviewItem.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/admin/payments/{payment_id}/resolve",
    response_model=PaymentReviewItem,
    dependencies=[Depends(require_permission("payments.review"))],
)
def admin_resolve_payment_review(
    payment_id: str,
    payload: PaymentReviewResolveRequest,
    user: CurrentUser,
    uow: UoW,
):
    item = payment_service.resolve_review_payment(
        uow, user, payment_id, payload.action, payload.note
    )
    return PaymentReviewItem.model_validate(item)


# --- Audit Events (ADMIN only) --------------------------------------------
@router.get("/admin/audit-events", response_model=PageOut[AuditEventOut], dependencies=_admin_only)
def admin_list_audit_events(
    uow: UoW,
    entity_type: Optional[str] = Query(default=None),
    entity_id: Optional[str] = Query(default=None),
    actor_user_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    from_date: Optional[str] = Query(default=None),
    to_date: Optional[str] = Query(default=None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
):
    items, total = admin_service.list_audit_events(
        uow,
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        action=action,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )
    return PageOut[AuditEventOut](
        items=[AuditEventOut.model_validate(e) for e in items],
        total=total,
        page=page,
        page_size=page_size,
    )
