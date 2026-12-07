"""Catalog schemas (categories, products, variants, specs)."""
from __future__ import annotations

from typing import Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel, ConfigDict, Field

from app.core.enums import ItemStatus

T = TypeVar("T")


class PageOut(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int


class BrandFacetCount(BaseModel):
    brand: str
    count: int


class CategoryFacetCount(BaseModel):
    category_id: str
    category_name: str
    count: int


class PriceBucketFacetCount(BaseModel):
    key: str
    label: str
    min: int
    max: Optional[int] = None
    count: int


class ProductSearchFacets(BaseModel):
    brands: List[BrandFacetCount] = []
    categories: List[CategoryFacetCount] = []
    price_buckets: List[PriceBucketFacetCount] = []
    in_stock: int = 0


class ProductListOut(PageOut[T], Generic[T]):
    facets: Optional[ProductSearchFacets] = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    description: Optional[str]
    status: str


class CategoryInput(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: Optional[str] = None
    status: ItemStatus = ItemStatus.ACTIVE


class CategoryPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    description: Optional[str] = None
    status: Optional[ItemStatus] = None


class SpecDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    category_id: str
    code: str
    name: str
    unit: Optional[str]
    is_filterable: bool
    sort_order: int


class SpecDefinitionInput(BaseModel):
    code: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=150)
    unit: Optional[str] = None
    is_filterable: bool = True


class SpecDefinitionPatch(BaseModel):
    code: Optional[str] = Field(default=None, min_length=2, max_length=60)
    name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    unit: Optional[str] = None
    is_filterable: Optional[bool] = None


class SpecValueInput(BaseModel):
    definition_id: str
    value_text: str = Field(min_length=1, max_length=255)


class VariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    product_id: str
    sku: str
    barcode: Optional[str] = None
    variant_name: str
    price_vnd: int
    low_stock_threshold: Optional[int] = None
    version: int = 1
    status: str
    available_qty: Optional[int] = None
    specs: Optional[List[dict]] = None


class VariantInput(BaseModel):
    sku: str = Field(min_length=2, max_length=80)
    barcode: Optional[str] = Field(default=None, max_length=80)
    variant_name: str = Field(min_length=2, max_length=255)
    price_vnd: int = Field(ge=0)
    low_stock_threshold: Optional[int] = Field(default=None, ge=0)
    status: ItemStatus = ItemStatus.ACTIVE


class VariantPatch(BaseModel):
    sku: Optional[str] = Field(default=None, min_length=2, max_length=80)
    barcode: Optional[str] = Field(default=None, max_length=80)
    variant_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    price_vnd: Optional[int] = Field(default=None, ge=0)
    low_stock_threshold: Optional[int] = Field(default=None, ge=0)
    status: Optional[ItemStatus] = None
    version: Optional[int] = Field(default=None, ge=1)


class ProductImageOut(BaseModel):
    id: str
    product_id: str
    variant_id: Optional[str] = None
    position: int
    alt: Optional[str] = None
    width: int
    height: int
    url_320: str
    url_800: str
    url_1600: str


class ProductImageReorderInput(BaseModel):
    image_ids: List[str] = Field(min_length=1)


class ProductImagePatch(BaseModel):
    alt: Optional[str] = Field(default=None, max_length=255)
    variant_id: Optional[str] = None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    category_id: str
    name: str
    slug: Optional[str] = None
    brand: Optional[str]
    description: Optional[str]
    image_url: Optional[str]
    gallery_urls: List[str] = []
    images: List[ProductImageOut] = []
    version: int = 1
    status: str
    variants: List[VariantOut] = []


class ProductInput(BaseModel):
    category_id: str
    name: str = Field(min_length=2, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=280)
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    gallery_urls: Optional[Union[str, List[str]]] = None
    status: ItemStatus = ItemStatus.ACTIVE


class ProductPatch(BaseModel):
    category_id: Optional[str] = None
    name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=280)
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    gallery_urls: Optional[Union[str, List[str]]] = None
    status: Optional[ItemStatus] = None
    version: Optional[int] = Field(default=None, ge=1)
