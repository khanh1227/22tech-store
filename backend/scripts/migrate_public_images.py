"""Idempotent migration script: import frontend/public/images referenced by products into storage + product_images.

Does NOT delete original files in frontend/public/images.
Usage:
    python -m scripts.migrate_public_images [--dry-run] [--public-dir ../frontend/public]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy import select

from app.core.db import session_scope
from app.integrations.storage import get_storage
from app.models import Product, ProductImage
from app.repositories.uow import SqlAlchemyUnitOfWork
from app.services.image_service import upload_product_image


def migrate_public_images(
    *,
    public_dir: Path,
    dry_run: bool = False,
) -> dict[str, int]:
    stats = {"scanned": 0, "migrated": 0, "skipped_existing": 0, "skipped_missing": 0}
    storage = get_storage()

    with session_scope() as session:
        products = session.scalars(select(Product).order_by(Product.created_at.asc())).all()
        for prod in products:
            stats["scanned"] += 1
            existing = session.scalar(
                select(ProductImage.id).where(ProductImage.product_id == prod.id)
            )
            if existing is not None:
                stats["skipped_existing"] += 1
                continue

            raw_url = (prod.image_url or "").strip()
            if not raw_url.startswith("/images/"):
                stats["skipped_missing"] += 1
                continue

            src_path = (public_dir / raw_url.lstrip("/")).resolve()
            if public_dir.resolve() not in src_path.parents or not src_path.is_file():
                stats["skipped_missing"] += 1
                continue

            if dry_run:
                stats["migrated"] += 1
                print(f"[dry-run] would migrate {prod.name}: {src_path}")
                continue

            raw_bytes = src_path.read_bytes()
            uow = SqlAlchemyUnitOfWork(session, owns_session=False)
            upload_product_image(
                uow,
                prod.id,
                raw_bytes,
                alt=prod.name,
                storage=storage,
            )
            stats["migrated"] += 1
            print(f"[migrated] {prod.name} <- {src_path.name}")

    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate frontend/public/images into storage + product_images")
    parser.add_argument("--dry-run", action="store_true", help="Inspect without writing storage or DB")
    parser.add_argument(
        "--public-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "frontend" / "public",
        help="Path to frontend/public directory",
    )
    args = parser.parse_args()
    stats = migrate_public_images(public_dir=args.public_dir, dry_run=args.dry_run)
    print(f"[migrate_public_images] done: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
