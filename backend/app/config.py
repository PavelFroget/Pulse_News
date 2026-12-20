import logging
import secrets
from hashlib import sha256
from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from backend.config.ads import AdTarget, BillboardId
from backend.config.database import DatabaseSettings
from backend.config.dedup import DedupSettings

BASE_DIR = Path(__file__).resolve().parent.parent
# Public legacy defaults and sample values are not valid non-demo secrets.
KNOWN_INSECURE_KEY_HASHES = {
    "ed7639d5ac285e8ac8864642064e391975afd0b03f259873071e9bce4d31bf30",
    "82a70e6bcbe265732f1fc1a701b56e38060e9deb4b84e3635714d76b9c2fd926",
    "17ad58a5461b4b0b89de749d5071d687bffb6c33c35b0fa58f82d47907c3e479",
    "b3cf5152a10b7a596ff461bfb6e04203341d08239fc80a56ce135f187ef29e6e",
}

logger = logging.getLogger("pulsenews.config")


class Settings(DatabaseSettings, DedupSettings):
    PAYMENT_MODE: str = Field(default="test", pattern="^(test|disabled)$")
    PAYMENT_WEBHOOK_SECRET: str = Field(default="", repr=False)

    PROJECT_NAME: str = "PulseNews — агрегатор новостей"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"

    # --- Database ---
    DB_PATH: Path = BASE_DIR / "news_aggregator.db"
    DATABASE_URL: str = Field(default="", repr=False)
    ASYNC_DATABASE_URL: str = Field(default="", repr=False)
    REQUIRE_POSTGRES: bool = False

    # --- JWT ---
    SECRET_KEY: str = Field(default="", repr=False)
    ALGORITHM: str = "HS256"
    USE_PULSE_HEADER: bool = False  # Serverless ingress reserves Authorization for IAM.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0, le=15)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, gt=0, le=30)

    # --- App behaviour ---
    ENV: str = "development"
    SEED_ON_START: bool = True
    ENABLE_SCHEDULER: bool = False
    SCHEDULER_INTERVAL_MINUTES: int = 30
    ENABLE_TELEGRAM_PARSING: bool = False
    TELEGRAM_API_ID: int | None = Field(default=None, gt=0)
    TELEGRAM_API_HASH: SecretStr | None = None
    TELEGRAM_SESSION: SecretStr | None = None
    TELEGRAM_FETCH_LIMIT: int = Field(default=35, ge=1, le=200)
    CORS_ORIGINS: str = ""
    FRONTEND_URL: str = "http://localhost:5173"
    TRUSTED_PROXIES: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"

    AD_REDIRECT_TARGETS: dict[BillboardId, AdTarget] = Field(default_factory=dict)

    # --- Auth cookies & CSRF ---
    COOKIE_SECURE: Optional[bool] = None

    # --- Security & Rate Limiting (Brute-force protection) ---
    AUTH_RATE_LIMIT_ENABLED: bool = True
    AUTH_MAX_FAILED_ATTEMPTS: int = 5
    AUTH_LOCKOUT_SECONDS: int = 300
    AUTH_ATTEMPT_WINDOW_SECONDS: int = 300
    API_RATE_LIMIT_ENABLED: bool = True
    FEED_CACHE_TTL_SECONDS: int = Field(default=0, ge=0, le=60)
    ML_RATE_LIMIT_ENABLED: bool = True
    ML_RATE_LIMIT_PER_MINUTE: int = 60
    ML_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # --- ML Deduplication & Clustering ---
    ML_DEDUP_ENABLED: bool = True
    ML_DEDUP_SIMILARITY_THRESHOLD: float = 0.60
    ML_DEDUP_WINDOW_HOURS: int = 48

    # --- Crawler ---
    DEFAULT_PARSE_TIMEOUT: int = 10
    MAX_TEXT_LENGTH: int = 20000
    PARSER_MAX_ITEMS_PER_SOURCE: int = Field(default=15, ge=1, le=200)
    PARSER_ENRICH_LIMIT: int = Field(default=2, ge=0, le=50)
    PARSER_ENRICH_TIMEOUT: float = Field(default=3.0, gt=0, le=30)
    PARSE_RUN_STALE_SECONDS: int = Field(default=180, ge=30)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)

    def model_post_init(self, __context) -> None:
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite:///{self.DB_PATH}"
        self.ASYNC_DATABASE_URL = self.DATABASE_URL.replace("sqlite:///", "sqlite+aiosqlite:///", 1)

        requires_strong_secret = self.is_production or self.REQUIRE_POSTGRES
        if not self.SECRET_KEY.strip():
            if requires_strong_secret:
                raise RuntimeError("Set a private SECRET_KEY of at least 32 bytes for production")
            self.SECRET_KEY = secrets.token_urlsafe(48)
            logger.warning(
                "SECRET_KEY is not configured; generated an ephemeral key. "
                "Set SECRET_KEY in production to keep sessions valid across restarts."
            )
        if requires_strong_secret:
            key = self.SECRET_KEY.encode()
            if len(key) < 32 or sha256(key).hexdigest() in KNOWN_INSECURE_KEY_HASHES:
                raise RuntimeError("Set a private SECRET_KEY of at least 32 bytes for production")
        if self.REQUIRE_POSTGRES and not self.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
            raise RuntimeError("Set a PostgreSQL DATABASE_URL when REQUIRE_POSTGRES is enabled")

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
