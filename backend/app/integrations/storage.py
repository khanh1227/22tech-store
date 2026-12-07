"""Media object storage abstraction: LocalStorage (dev/single-node) and S3Storage (MinIO/S3)."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class StorageBackend(Protocol):
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str: ...
    def delete(self, key: str) -> None: ...
    def url(self, key: str) -> str: ...


def _sanitize_key(key: str) -> str:
    cleaned = key.strip().lstrip("/").replace("\\", "/")
    parts = [p for p in cleaned.split("/") if p and p not in (".", "..")]
    if not parts:
        raise ValueError("Invalid empty storage key")
    return "/".join(parts)


class LocalStorage:
    """Stores objects on local filesystem under MEDIA_ROOT and serves via /media/..."""

    def __init__(self, media_root: str, public_base_url: str = "") -> None:
        self._root = Path(media_root).resolve()
        self._public_base = public_base_url.strip().rstrip("/")

    def _path_for(self, key: str) -> Path:
        safe = _sanitize_key(key)
        target = (self._root / safe).resolve()
        if self._root not in target.parents and target != self._root:
            raise ValueError("Path traversal detected in storage key")
        return target

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        safe = _sanitize_key(key)
        target = self._path_for(safe)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return safe

    def delete(self, key: str) -> None:
        target = self._path_for(key)
        if target.is_file():
            target.unlink()

    def url(self, key: str) -> str:
        safe = _sanitize_key(key)
        if self._public_base:
            return f"{self._public_base}/{safe}"
        return f"/media/{safe}"


class S3Storage:
    """S3-compatible object storage backend (MinIO / AWS S3)."""

    def __init__(
        self,
        *,
        bucket: str,
        region: str,
        endpoint_url: str | None,
        access_key_id: str | None,
        secret_access_key: str | None,
        public_base_url: str,
    ) -> None:
        import boto3

        self._bucket = bucket
        self._endpoint_url = (endpoint_url or "").rstrip("/")
        self._public_base = public_base_url.strip().rstrip("/")
        self._client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        safe = _sanitize_key(key)
        self._client.put_object(
            Bucket=self._bucket,
            Key=safe,
            Body=data,
            ContentType=content_type,
        )
        return safe

    def delete(self, key: str) -> None:
        safe = _sanitize_key(key)
        self._client.delete_object(Bucket=self._bucket, Key=safe)

    def url(self, key: str) -> str:
        safe = _sanitize_key(key)
        if self._public_base:
            return f"{self._public_base}/{safe}"
        if self._endpoint_url:
            return f"{self._endpoint_url}/{self._bucket}/{safe}"
        return f"https://{self._bucket}.s3.amazonaws.com/{safe}"


def get_storage() -> StorageBackend:
    settings = get_settings()
    backend = (settings.STORAGE_BACKEND or "local").strip().lower()
    if backend == "s3":
        if not settings.S3_BUCKET:
            raise RuntimeError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        return S3Storage(
            bucket=settings.S3_BUCKET,
            region=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
            access_key_id=settings.S3_ACCESS_KEY_ID,
            secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            public_base_url=settings.MEDIA_PUBLIC_BASE_URL,
        )
    return LocalStorage(
        media_root=settings.MEDIA_ROOT,
        public_base_url=settings.MEDIA_PUBLIC_BASE_URL,
    )
