import logging
import os
import secrets
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

logger = logging.getLogger("pulsenews.config")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(BaseSettings):
    PROJECT_NAME: str = "PulseNews — агрегатор новостей"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"

    # --- Database ---
    DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "news_aggregator.db")))
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    ASYNC_DATABASE_URL: str = ""

    # --- JWT ---
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))

    # --- App behaviour ---
    ENV: str = os.getenv("ENV", "development")
    SEED_ON_START: bool = _bool(os.getenv("SEED_ON_START"), True)
    ENABLE_SCHEDULER: bool = _bool(os.getenv("ENABLE_SCHEDULER"), False)
    SCHEDULER_INTERVAL_MINUTES: int = int(os.getenv("SCHEDULER_INTERVAL_MINUTES", "30"))
    ENABLE_TELEGRAM_PARSING: bool = _bool(os.getenv("ENABLE_TELEGRAM_PARSING"), False)
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    FRONTEND_URL: str = "http://localhost:5173"
    TRUSTED_PROXIES: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"

    # --- Auth cookies & CSRF ---
    COOKIE_SECURE: Optional[bool] = None

    # --- Security & Rate Limiting (Brute-force protection) ---
    AUTH_RATE_LIMIT_ENABLED: bool = _bool(os.getenv("AUTH_RATE_LIMIT_ENABLED"), True)
    AUTH_MAX_FAILED_ATTEMPTS: int = int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS", "5"))
    AUTH_LOCKOUT_SECONDS: int = int(os.getenv("AUTH_LOCKOUT_SECONDS", "300"))
    AUTH_ATTEMPT_WINDOW_SECONDS: int = int(os.getenv("AUTH_ATTEMPT_WINDOW_SECONDS", "300"))
    ML_RATE_LIMIT_ENABLED: bool = _bool(os.getenv("ML_RATE_LIMIT_ENABLED"), True)
    ML_RATE_LIMIT_PER_MINUTE: int = int(os.getenv("ML_RATE_LIMIT_PER_MINUTE", "60"))
    ML_RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("ML_RATE_LIMIT_WINDOW_SECONDS", "60"))

    # --- ML Deduplication & Clustering ---
    ML_DEDUP_ENABLED: bool = _bool(os.getenv("ML_DEDUP_ENABLED"), True)
    ML_DEDUP_SIMILARITY_THRESHOLD: float = float(os.getenv("ML_DEDUP_SIMILARITY_THRESHOLD", "0.60"))
    ML_DEDUP_WINDOW_HOURS: int = int(os.getenv("ML_DEDUP_WINDOW_HOURS", "48"))

    # --- Crawler ---
    DEFAULT_PARSE_TIMEOUT: int = int(os.getenv("DEFAULT_PARSE_TIMEOUT", "10"))
    MAX_TEXT_LENGTH: int = int(os.getenv("MAX_TEXT_LENGTH", "20000"))

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def model_post_init(self, __context) -> None:
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite:///{self.DB_PATH}"
        self.ASYNC_DATABASE_URL = self.DATABASE_URL.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        if not self.SECRET_KEY.strip():
            self.SECRET_KEY = secrets.token_urlsafe(48)
            logger.warning(
                "SECRET_KEY is not configured; generated an ephemeral key. "
                "Set SECRET_KEY in production to keep sessions valid across restarts."
            )

    @property
    def cors_origins(self) -> list[str]:
        raw = (self.CORS_ORIGINS or "").strip()
        if not raw:
            return []
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]

    @property
    def cors_allow_credentials(self) -> bool:
        return "*" not in self.cors_origins

    @property
    def is_production(self) -> bool:
        return (self.ENV or "").strip().lower() in {"prod", "production"}

    @property
    def cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return bool(self.COOKIE_SECURE)
        return self.is_production


settings = Settings()
