"""Catalog endpoints: public listing/detail + category/specs (docs/05 §3)."""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Query

from app.repositories.uow import UoW
from app.schemas import CategoryOut, ProductOut
from app.schemas.catalog import ProductListOut, ProductSearchFacets
from app.services import catalog_service

router = APIRouter()


@router.get("/categories", response_model=List[CategoryOut])
def list_categories(uow: UoW):
    return catalog_service.list_active_categories(uow)


@router.get("/categories/{category_id}/specs", response_model=List[dict])
def category_specs(category_id: str, uow: UoW):
    return catalog_service.list_category_specs_public(uow, category_id)


@router.get("/catalog/facets")
def catalog_facets(
    uow: UoW,
    category_id: Optional[str] = Query(default=None),
):
    return catalog_service.get_catalog_facets(uow, category_id=category_id)


@router.get("/products", response_model=ProductListOut[ProductOut], response_model_exclude_none=True)
def list_products(
    uow: UoW,
    search: Optional[str] = Query(default=None),
    category_id: Optional[str] = Query(default=None),
    brand: Optional[str] = Query(default=None),
    min_price: Optional[int] = Query(default=None, ge=0),
    max_price: Optional[int] = Query(default=None, ge=0),
    spec: Optional[List[str]] = Query(default=None),
    sort: Optional[str] = Query(default=None),
    include_facets: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
):
    items, total = catalog_service.list_products(
        uow,
        search=search,
        category_id=category_id,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        spec_filters=spec,
        sort=sort,
        page=page,
        page_size=page_size,
        active_only=True,
    )
    facets_data = None
    if include_facets:
        raw_facets = catalog_service.get_filtered_facets(
            uow,
            search=search,
            category_id=category_id,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            spec_filters=spec,
            active_only=True,
        )
        facets_data = ProductSearchFacets.model_validate(raw_facets)
    return ProductListOut[ProductOut](
        items=[ProductOut.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        facets=facets_data,
    )


@router.get("/products/{product_id}", response_model=ProductOut)
def product_detail(product_id: str, uow: UoW):
    detail = catalog_service.get_product_detail(uow, product_id, active_only=True)
    return ProductOut.model_validate(detail)
