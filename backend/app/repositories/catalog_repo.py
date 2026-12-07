"""SQLAlchemy repositories for categories, products, variants, and specs."""
from __future__ import annotations

from typing import Iterable, List, Optional

from sqlalchemy import Select, case, delete as sa_delete, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.enums import ItemStatus
from app.domain.search import build_product_search_text, expand_search_query_groups
from app.models import (
    CartItem,
    Category,
    Inventory,
    OrderItem,
    Product,
    ProductImage,
    ProductVariant,
    SpecDefinition,
    SpecValue,
    StockAdjustment,
    StockMovement,
    StockReceiptItem,
    StockReservation,
)
from app.repositories._helpers import paginate_scalars


class SqlAlchemyCategoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, category_id: str) -> Optional[Category]:
        return self._session.get(Category, category_id)

    def get_by_name(self, name: str) -> Optional[Category]:
        return self._session.scalar(select(Category).where(Category.name == name))

    def list_active(self) -> list[Category]:
        return list(
            self._session.scalars(
                select(Category)
                .where(Category.status == ItemStatus.ACTIVE.value)
                .order_by(Category.name)
            ).all()
        )

    def list_paginated(
        self, *, page: int = 1, page_size: int = 20, search: Optional[str] = None, status: Optional[str] = None
    ) -> tuple[list[Category], int]:
        stmt = select(Category).order_by(Category.name)
        if status:
            stmt = stmt.where(Category.status == status)
        if search and search.strip():
            stmt = stmt.where(Category.name.icontains(search.strip(), autoescape=True))
        return paginate_scalars(self._session, stmt, page, page_size)

    def count_products(self, category_id: str) -> int:
        return int(
            self._session.scalar(
                select(func.count(Product.id)).where(Product.category_id == category_id)
            )
            or 0
        )

    def add(self, category: Category) -> Category:
        self._session.add(category)
        return category

    def delete(self, category: Category) -> None:
        self._session.delete(category)


class SqlAlchemyProductRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, product_id: str) -> Optional[Product]:
        return self._session.get(Product, product_id)

    def get_by_slug(self, slug: str) -> Optional[Product]:
        return self._session.scalar(select(Product).where(Product.slug == slug))

    def get_by_ids(self, product_ids: Iterable[str]) -> dict[str, Product]:
        ids = sorted({pid for pid in product_ids if pid})
        if not ids:
            return {}
        rows = self._session.scalars(select(Product).where(Product.id.in_(ids))).all()
        return {p.id: p for p in rows}

    def list_all_active(self) -> list[Product]:
        return list(
            self._session.scalars(
                select(Product)
                .where(Product.status == ItemStatus.ACTIVE.value)
                .order_by(Product.created_at.desc(), Product.id.asc())
            ).all()
        )

    def _apply_product_filters(
        self,
        stmt: Select,
        *,
        search: Optional[str] = None,
        category_id: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        spec_filters: Optional[List[str]] = None,
        active_only: bool = True,
    ) -> Select:
        if active_only:
            stmt = stmt.where(Product.status == ItemStatus.ACTIVE.value)
        if category_id:
            cat_ids = [c.strip() for c in category_id.split(",") if c.strip()]
            if len(cat_ids) == 1:
                stmt = stmt.where(Product.category_id == cat_ids[0])
            elif len(cat_ids) > 1:
                stmt = stmt.where(Product.category_id.in_(cat_ids))
        if brand:
            brand_list = [b.strip() for b in brand.split(",") if b.strip()]
            if len(brand_list) == 1:
                stmt = stmt.where(Product.brand.ilike(f"%{brand_list[0]}%"))
            elif len(brand_list) > 1:
                stmt = stmt.where(or_(*[Product.brand.ilike(f"%{b}%") for b in brand_list]))
        if search:
            groups = expand_search_query_groups(search)
            for group in groups:
                if len(group) == 1:
                    stmt = stmt.where(Product.search_text.like(f"%{group[0]}%"))
                else:
                    stmt = stmt.where(
                        or_(*[Product.search_text.like(f"%{term}%") for term in group])
                    )

        if min_price is not None or max_price is not None:
            sub = select(ProductVariant.product_id).where(ProductVariant.status == ItemStatus.ACTIVE.value)
            if min_price is not None:
                sub = sub.where(ProductVariant.price_vnd >= min_price)
            if max_price is not None:
                sub = sub.where(ProductVariant.price_vnd <= max_price)
            stmt = stmt.where(Product.id.in_(sub))

        if spec_filters:
            for spec in spec_filters:
                if ":" not in spec:
                    continue
                code, value = spec.split(":", 1)
                sub2 = (
                    select(ProductVariant.id)
                    .join(SpecValue, SpecValue.variant_id == ProductVariant.id)
                    .join(SpecDefinition, SpecValue.definition_id == SpecDefinition.id)
                    .where(
                        SpecDefinition.code == code,
                        SpecValue.value_text == value,
                        ProductVariant.status == ItemStatus.ACTIVE.value,
                    )
                )
                stmt = stmt.where(
                    Product.id.in_(select(ProductVariant.product_id).where(ProductVariant.id.in_(sub2)))
                )
        return stmt

    def list_filtered(
        self,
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
    ) -> tuple[list[Product], int]:
        stmt = self._apply_product_filters(
            select(Product),
            search=search,
            category_id=category_id,
            brand=brand,
            min_price=min_price,
            max_price=max_price,
            spec_filters=spec_filters,
            active_only=active_only,
        )
        if status:
            stmt = stmt.where(Product.status == status)

        if sort in ("price_asc", "price_desc"):
            min_price_sub = (
                select(
                    ProductVariant.product_id.label("pid"),
                    func.min(ProductVariant.price_vnd).label("min_price"),
                )
                .where(ProductVariant.status == ItemStatus.ACTIVE.value)
                .group_by(ProductVariant.product_id)
                .subquery()
            )
            stmt = stmt.outerjoin(min_price_sub, Product.id == min_price_sub.c.pid)
            price_col = func.coalesce(min_price_sub.c.min_price, 0)
            stmt = stmt.order_by(
                price_col.asc() if sort == "price_asc" else price_col.desc(),
                Product.id.asc(),
            )
        elif sort == "name_asc":
            stmt = stmt.order_by(Product.name.asc(), Product.id.asc())
        else:
            stmt = stmt.order_by(Product.created_at.desc(), Product.id.asc())
        return paginate_scalars(self._session, stmt, page, page_size)

    def compute_filtered_facets(
        self,
        *,
        search: Optional[str] = None,
        category_id: Optional[str] = None,
        brand: Optional[str] = None,
        min_price: Optional[int] = None,
        max_price: Optional[int] = None,
        spec_filters: Optional[List[str]] = None,
        active_only: bool = True,
    ) -> dict:
        """Compute brand, category, price bucket, and in-stock counts in SQL under the same filters."""
        filtered_ids_sub = (
            self._apply_product_filters(
                select(Product.id),
                search=search,
                category_id=category_id,
                brand=brand,
                min_price=min_price,
                max_price=max_price,
                spec_filters=spec_filters,
                active_only=active_only,
            )
            .subquery()
        )

        brand_rows = self._session.execute(
            select(Product.brand, func.count(Product.id))
            .where(Product.id.in_(select(filtered_ids_sub.c.id)), Product.brand.isnot(None))
            .group_by(Product.brand)
            .order_by(func.count(Product.id).desc(), Product.brand.asc())
        ).all()
        brands = [
            {"brand": str(b), "count": int(cnt)}
            for b, cnt in brand_rows
            if b and str(b).strip()
        ]

        cat_rows = self._session.execute(
            select(Category.id, Category.name, func.count(Product.id))
            .join(Category, Category.id == Product.category_id)
            .where(Product.id.in_(select(filtered_ids_sub.c.id)))
            .group_by(Category.id, Category.name)
            .order_by(func.count(Product.id).desc(), Category.name.asc())
        ).all()
        categories = [
            {"category_id": str(cid), "category_name": str(cname), "count": int(cnt)}
            for cid, cname, cnt in cat_rows
        ]

        min_var_sub = (
            select(
                ProductVariant.product_id.label("pid"),
                func.min(ProductVariant.price_vnd).label("min_price"),
            )
            .where(ProductVariant.status == ItemStatus.ACTIVE.value)
            .group_by(ProductVariant.product_id)
            .subquery()
        )
        pcol = min_var_sub.c.min_price
        bucket_row = self._session.execute(
            select(
                func.coalesce(func.sum(case((pcol < 5_000_000, 1), else_=0)), 0),
                func.coalesce(
                    func.sum(case(((pcol >= 5_000_000) & (pcol < 15_000_000), 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case(((pcol >= 15_000_000) & (pcol < 30_000_000), 1), else_=0)), 0
                ),
                func.coalesce(func.sum(case((pcol >= 30_000_000, 1), else_=0)), 0),
            )
            .select_from(filtered_ids_sub)
            .join(min_var_sub, min_var_sub.c.pid == filtered_ids_sub.c.id)
        ).one()
        price_buckets = [
            {"key": "under_5m", "label": "Dưới 5 triệu", "min": 0, "max": 4_999_999, "count": int(bucket_row[0] or 0)},
            {"key": "5m_15m", "label": "5 - 15 triệu", "min": 5_000_000, "max": 14_999_999, "count": int(bucket_row[1] or 0)},
            {"key": "15m_30m", "label": "15 - 30 triệu", "min": 15_000_000, "max": 29_999_999, "count": int(bucket_row[2] or 0)},
            {"key": "over_30m", "label": "Trên 30 triệu", "min": 30_000_000, "max": None, "count": int(bucket_row[3] or 0)},
        ]

        in_stock_exists = exists(
            select(ProductVariant.id)
            .join(Inventory, Inventory.variant_id == ProductVariant.id)
            .where(
                ProductVariant.product_id == filtered_ids_sub.c.id,
                ProductVariant.status == ItemStatus.ACTIVE.value,
                (Inventory.on_hand_qty - Inventory.held_qty) > 0,
            )
        )
        in_stock_count = int(
            self._session.scalar(
                select(func.count(filtered_ids_sub.c.id)).where(in_stock_exists)
            )
            or 0
        )

        return {
            "brands": brands,
            "categories": categories,
            "price_buckets": price_buckets,
            "in_stock": in_stock_count,
        }

    def refresh_search_text(self, product_id: str) -> None:
        product = self._session.get(Product, product_id)
        if product is None:
            return
        cat = self._session.get(Category, product.category_id)
        variants = self._session.scalars(
            select(ProductVariant).where(ProductVariant.product_id == product.id)
        ).all()
        variant_ids = [v.id for v in variants]
        attrs: list[str] = []
        if variant_ids:
            vals = self._session.execute(
                select(SpecDefinition.name, SpecValue.value_text)
                .join(SpecDefinition, SpecValue.definition_id == SpecDefinition.id)
                .where(SpecValue.variant_id.in_(variant_ids))
            ).all()
            attrs = [f"{def_name} {val_text}" for def_name, val_text in vals if val_text]
        product.search_text = build_product_search_text(
            name=product.name,
            brand=product.brand,
            category_name=cat.name if cat else None,
            variant_skus=[v.sku for v in variants],
            variant_names=[v.variant_name for v in variants],
            variant_attributes=attrs,
        )

    def refresh_search_text_for_category(self, category_id: str) -> None:
        pids = self._session.scalars(
            select(Product.id).where(Product.category_id == category_id)
        ).all()
        for pid in pids:
            self.refresh_search_text(pid)

    def list_facets(self, *, category_id: Optional[str] = None) -> dict:
        brand_rows = self._session.scalars(
            select(Product.brand)
            .where(Product.status == ItemStatus.ACTIVE.value, Product.brand.isnot(None))
            .distinct()
        ).all()
        brands = sorted({b.strip() for b in brand_rows if b and b.strip()}, key=lambda s: s.lower())

        specs: list[dict] = []
        if category_id and "," not in category_id:
            defs = self._session.scalars(
                select(SpecDefinition)
                .where(
                    SpecDefinition.category_id == category_id,
                    SpecDefinition.is_filterable.is_(True),
                )
                .order_by(SpecDefinition.name.asc())
            ).all()
            if defs:
                def_ids = [d.id for d in defs]
                val_rows = self._session.execute(
                    select(SpecValue.definition_id, SpecValue.value_text)
                    .join(ProductVariant, SpecValue.variant_id == ProductVariant.id)
                    .join(Product, ProductVariant.product_id == Product.id)
                    .where(
                        SpecValue.definition_id.in_(def_ids),
                        Product.status == ItemStatus.ACTIVE.value,
                        Product.category_id == category_id,
                        ProductVariant.status == ItemStatus.ACTIVE.value,
                    )
                    .distinct()
                ).all()
                vals_by_def: dict[str, set[str]] = {did: set() for did in def_ids}
                for did, val_text in val_rows:
                    if val_text and val_text.strip():
                        vals_by_def[did].add(val_text.strip())
                for d in defs:
                    values = sorted(vals_by_def.get(d.id, set()), key=lambda s: s.lower())
                    if values:
                        specs.append(
                            {
                                "code": d.code,
                                "name": d.name,
                                "unit": d.unit,
                                "values": values,
                            }
                        )
        return {"brands": brands, "specs": specs}

    def add(self, product: Product) -> Product:
        self._session.add(product)
        return product

    def delete(self, product: Product) -> None:
        self._session.delete(product)

    def list_images_by_product_ids(self, product_ids: Iterable[str]) -> dict[str, list[ProductImage]]:
        ids = sorted({pid for pid in product_ids if pid})
        grouped: dict[str, list[ProductImage]] = {pid: [] for pid in ids}
        if not ids:
            return grouped
        rows = self._session.scalars(
            select(ProductImage)
            .where(ProductImage.product_id.in_(ids))
            .order_by(ProductImage.position.asc(), ProductImage.created_at.asc())
        ).all()
        for img in rows:
            grouped.setdefault(img.product_id, []).append(img)
        return grouped

    def get_image_by_id(self, image_id: str) -> Optional[ProductImage]:
        return self._session.get(ProductImage, image_id)

    def add_image(self, image: ProductImage) -> ProductImage:
        self._session.add(image)
        return image

    def delete_image(self, image: ProductImage) -> None:
        self._session.delete(image)


class SqlAlchemyVariantRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, variant_id: str) -> Optional[ProductVariant]:
        return self._session.get(ProductVariant, variant_id)

    def get_by_sku(self, sku: str) -> Optional[ProductVariant]:
        return self._session.scalar(select(ProductVariant).where(ProductVariant.sku == sku))

    def get_by_barcode(self, barcode: str) -> Optional[ProductVariant]:
        return self._session.scalar(select(ProductVariant).where(ProductVariant.barcode == barcode))

    def lookup_by_code(self, code: str) -> Optional[ProductVariant]:
        return self._session.scalar(
            select(ProductVariant).where(
                or_(ProductVariant.sku == code, ProductVariant.barcode == code)
            )
        )

    def get_by_ids(self, variant_ids: Iterable[str]) -> dict[str, ProductVariant]:
        ids = sorted({vid for vid in variant_ids if vid})
        if not ids:
            return {}
        rows = self._session.scalars(select(ProductVariant).where(ProductVariant.id.in_(ids))).all()
        return {v.id: v for v in rows}

    def list_by_product_ids(
        self, product_ids: Iterable[str], *, active_only: bool = True
    ) -> dict[str, list[ProductVariant]]:
        ids = sorted({pid for pid in product_ids if pid})
        grouped: dict[str, list[ProductVariant]] = {pid: [] for pid in ids}
        if not ids:
            return grouped
        stmt = select(ProductVariant).where(ProductVariant.product_id.in_(ids))
        if active_only:
            stmt = stmt.where(ProductVariant.status == ItemStatus.ACTIVE.value)
        stmt = stmt.order_by(ProductVariant.sku)
        for v in self._session.scalars(stmt).all():
            grouped.setdefault(v.product_id, []).append(v)
        return grouped

    def list_active_paginated(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        sort_by: Optional[str] = None,
        sort_dir: str = "desc",
    ) -> tuple[list[ProductVariant], int]:
        stmt = select(ProductVariant).where(ProductVariant.status == ItemStatus.ACTIVE.value)
        if sort_by in ("on_hand_qty", "held_qty", "available_qty"):
            on_hand = func.coalesce(Inventory.on_hand_qty, 0)
            held = func.coalesce(Inventory.held_qty, 0)
            if sort_by == "on_hand_qty":
                sort_expr = on_hand
            elif sort_by == "held_qty":
                sort_expr = held
            else:
                raw_avail = on_hand - held
                sort_expr = case((raw_avail > 0, raw_avail), else_=0)
            order_col = sort_expr.asc() if sort_dir == "asc" else sort_expr.desc()
            stmt = stmt.outerjoin(Inventory, Inventory.variant_id == ProductVariant.id).order_by(
                order_col, ProductVariant.sku.asc()
            )
        else:
            stmt = stmt.order_by(ProductVariant.sku)
        return paginate_scalars(self._session, stmt, page, page_size)

    def has_historical_references(self, variant_ids: Iterable[str]) -> bool:
        ids = [vid for vid in set(variant_ids) if vid]
        if not ids:
            return False
        for model in (OrderItem, StockReceiptItem, StockAdjustment, StockMovement, StockReservation):
            found = self._session.scalar(select(model.id).where(model.variant_id.in_(ids)).limit(1))
            if found is not None:
                return True
        return False

    def add(self, variant: ProductVariant) -> ProductVariant:
        self._session.add(variant)
        return variant

    def delete(self, variant: ProductVariant) -> None:
        self._session.execute(sa_delete(CartItem).where(CartItem.variant_id == variant.id))
        self._session.execute(sa_delete(SpecValue).where(SpecValue.variant_id == variant.id))
        self._session.execute(sa_delete(Inventory).where(Inventory.variant_id == variant.id))
        for img in self._session.scalars(
            select(ProductImage).where(ProductImage.variant_id == variant.id)
        ).all():
            img.variant_id = None
        self._session.flush()
        self._session.delete(variant)


class SqlAlchemySpecRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_definition_by_id(self, spec_def_id: str) -> Optional[SpecDefinition]:
        return self._session.get(SpecDefinition, spec_def_id)

    def get_definition_by_code(self, category_id: str, code: str) -> Optional[SpecDefinition]:
        return self._session.scalar(
            select(SpecDefinition).where(
                SpecDefinition.category_id == category_id,
                SpecDefinition.code == code,
            )
        )

    def list_definitions_by_category(self, category_id: str) -> list[SpecDefinition]:
        return list(
            self._session.scalars(
                select(SpecDefinition)
                .where(SpecDefinition.category_id == category_id)
                .order_by(SpecDefinition.sort_order)
            ).all()
        )

    def add_definition(self, spec_def: SpecDefinition) -> SpecDefinition:
        self._session.add(spec_def)
        return spec_def

    def delete_definition(self, spec_def: SpecDefinition) -> None:
        self._session.execute(sa_delete(SpecValue).where(SpecValue.definition_id == spec_def.id))
        self._session.flush()
        self._session.delete(spec_def)

    def delete_definitions_by_category(self, category_id: str) -> None:
        for sd in self.list_definitions_by_category(category_id):
            self.delete_definition(sd)

    def list_values_joined(self, variant_ids: Iterable[str]) -> dict[str, list[dict]]:
        ids = sorted({vid for vid in variant_ids if vid})
        grouped: dict[str, list[dict]] = {vid: [] for vid in ids}
        if not ids:
            return grouped
        rows = self._session.execute(
            select(SpecValue, SpecDefinition)
            .join(SpecDefinition, SpecValue.definition_id == SpecDefinition.id)
            .where(SpecValue.variant_id.in_(ids))
            .order_by(SpecDefinition.sort_order, SpecDefinition.code)
        ).all()
        for sv, sd in rows:
            grouped.setdefault(sv.variant_id, []).append(
                {
                    "definition_id": sd.id,
                    "code": sd.code,
                    "name": sd.name,
                    "unit": sd.unit,
                    "value_text": sv.value_text,
                }
            )
        return grouped

    def upsert_variant_values(self, variant_id: str, values_by_def: dict[str, str]) -> None:
        existing = self._session.scalars(
            select(SpecValue).where(SpecValue.variant_id == variant_id)
        ).all()
        existing_by_def = {ev.definition_id: ev for ev in existing}

        for def_id, ev in existing_by_def.items():
            if def_id not in values_by_def:
                self._session.delete(ev)
            elif ev.value_text != values_by_def[def_id]:
                ev.value_text = values_by_def[def_id]

        for def_id, val in values_by_def.items():
            if def_id not in existing_by_def:
                self._session.add(
                    SpecValue(variant_id=variant_id, definition_id=def_id, value_text=val)
                )
        self._session.flush()
