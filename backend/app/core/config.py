"""Core application configuration via pydantic-settings (12-Factor / fail-fast)."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRET_PREFIXES = ("CHANGE_ME", "YOUR_")
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0"}


def _is_placeholder(value: Optional[str]) -> bool:
    if not value:
        return True
    upper = value.strip().upper()
    return any(upper.startswith(prefix) for prefix in _WEAK_SECRET_PREFIXES)


def _is_local_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _LOCAL_HOSTS


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_ENV: str = "development"
    APP_VERSION: str = "dev"
    RUN_BACKGROUND_JOBS: bool = True
    BACKEND_PUBLIC_BASE_URL: str = "http://localhost:8000"
    FRONTEND_BASE_URL: str = "http://localhost:5173"
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    ENABLE_API_DOCS: bool = False

    # Database (required via env / .env; fail-fast if missing)
    DATABASE_URL: str
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: int = 10
    DB_POOL_RECYCLE: int = 1800
    DB_STATEMENT_TIMEOUT_MS: int = 10000

    # Media / Object Storage
    STORAGE_BACKEND: str = "local"
    MEDIA_ROOT: str = "media"
    MEDIA_PUBLIC_BASE_URL: str = ""
    IMAGE_MAX_PIXELS: int = 40_000_000
    IMAGE_MAX_SIDE: int = 10_000
    S3_ENDPOINT_URL: Optional[str] = None
    S3_BUCKET: Optional[str] = None
    S3_REGION: str = "us-east-1"
    S3_ACCESS_KEY_ID: Optional[str] = None
    S3_SECRET_ACCESS_KEY: Optional[str] = None

    # Inventory / Low stock
    LOW_STOCK_DEFAULT: int = 5

    # Observability & Retention
    METRICS_TOKEN: Optional[str] = None
    PROMETHEUS_MULTIPROC_DIR: Optional[str] = None
    ERROR_LOG_RETENTION_DAYS: int = 90
    TOKEN_RETENTION_DAYS: int = 30

    # Redis (optional; enables shared rate limiting and distributed worker lock)
    REDIS_URL: Optional[str] = None

    # Reverse proxy / abuse protection
    TRUSTED_PROXIES: str = ""
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15

    # JWT & refresh tokens (required via env / .env; fail-fast if missing)
    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TTL_MINUTES: int = 15
    REFRESH_TOKEN_TTL_DAYS: int = 14
    REFRESH_COOKIE_NAME: str = "httt01_rt"

    # Seed credentials (explicitly provided via env / .env when running bootstrap)
    SEED_ADMIN_EMAIL: str = "admin@httt01.dev"
    SEED_ADMIN_PASSWORD: Optional[str] = None
    SEED_ADMIN_NAME: str = "Admin HTTT01"

    SEED_STAFF_EMAIL: str = "staff@httt01.dev"
    SEED_STAFF_PASSWORD: Optional[str] = None
    SEED_STAFF_NAME: str = "Nhân viên HTTT01"

    # Payment gateway (optional in dev/test when simulator enabled; required in production)
    PAYMENT_SIMULATOR_ENABLED: bool = False
    PAYMENT_SIMULATOR_SECRET: Optional[str] = None
    VNPAY_TMN_CODE: Optional[str] = None
    VNPAY_HASH_SECRET: Optional[str] = None
    VNPAY_PAYMENT_URL: str = "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html"
    VNPAY_API_URL: str = "https://sandbox.vnpayment.vn/merchant_webapi/api/transaction"
    VNPAY_LOCALE: str = "vn"
    VNPAY_BANK_CODE: str = ""
    SANDBOX_PAYMENT_TIMEOUT_MINUTES: int = 30
    PICKUP_HOLD_HOURS: int = 48
    FEATURE_COUNTER_SALE: bool = False
    FEATURE_PAY_AT_STORE: bool = False

    # Customer chatbot (LLM). Off by default; needs DEEPSEEK_API_KEY.
    CHATBOT_ENABLED: bool = False
    LLM_PROVIDER: str = "deepseek"
    DEEPSEEK_API_KEY: Optional[str] = None
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-flash"
    CHATBOT_TIMEOUT_SECONDS: int = 30
    CHATBOT_MAX_TOOL_ROUNDS: int = 5
    CHATBOT_MAX_HISTORY: int = 20
    CHATBOT_MAX_MESSAGE_CHARS: int = 1000
    CHATBOT_MAX_OUTPUT_TOKENS: int = 1024
    CHATBOT_DAILY_TOKEN_BUDGET: int = 2_000_000
    CHATBOT_RATE_LIMIT_PER_MINUTE: int = 20

    # Email / Outbox
    EMAIL_BACKEND: str = "console"
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM: str = "no-reply@httt01.dev"
    SMTP_STARTTLS: bool = True

    # Error logging (file + database)
    LOG_FORMAT: str = "text"
    LOG_DIR: str = "logs"
    LOG_FILE_NAME: str = "httt01_errors.log"
    LOG_LEVEL: str = "INFO"
    LOG_FILE_MAX_BYTES: int = 5 * 1024 * 1024
    LOG_FILE_BACKUP_COUNT: int = 5
    LOG_TO_FILE: bool = True
    LOG_TO_DB: bool = True
    LOG_DB_MIN_LEVEL: str = "WARNING"

    @model_validator(mode="after")
    def _validate_production_invariants(self) -> "Settings":
        if self.APP_ENV.strip().lower() != "production":
            return self
        if _is_placeholder(self.JWT_SECRET_KEY) or len(self.JWT_SECRET_KEY.strip()) < 32:
            raise ValueError("JWT_SECRET_KEY must be a non-placeholder secret >= 32 characters in production")
        if _is_local_url(self.BACKEND_PUBLIC_BASE_URL) or _is_local_url(self.FRONTEND_BASE_URL):
            raise ValueError("Public/frontend URLs must not point to localhost in production")
        for origin in self.FRONTEND_ORIGIN.split(","):
            if origin.strip() and _is_local_url(origin.strip()):
                raise ValueError("FRONTEND_ORIGIN must not include localhost in production")
        if _is_placeholder(self.VNPAY_TMN_CODE) or _is_placeholder(self.VNPAY_HASH_SECRET):
            raise ValueError("Real VNPAY_TMN_CODE and VNPAY_HASH_SECRET are required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
