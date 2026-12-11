import os
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from backend.config.ads import AdTarget, BillboardId
from backend.config.database import DatabaseSettings
from backend.config.dedup import DedupSettings

BASE_DIR = Path(__file__).resolve().parent.parent


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings(DatabaseSettings, DedupSettings):
    PAYMENT_MODE: str = Field(default="test", pattern="^(test|disabled)$")
    PAYMENT_WEBHOOK_SECRET: str = ""

    PROJECT_NAME: str = "PulseNews — агрегатор новостей"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"

    # --- Database ---
    DB_PATH: Path = Path(os.getenv("DB_PATH", str(BASE_DIR / "news_aggregator.db")))
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    ASYNC_DATABASE_URL: str = ""

    # --- JWT ---
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        "pulsenews-dev-secret-key-change-me-in-production-2026",
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0, le=15)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, gt=0, le=30)

    # --- App behaviour ---
    SEED_ON_START: bool = _bool(os.getenv("SEED_ON_START"), True)
    ENABLE_SCHEDULER: bool = _bool(os.getenv("ENABLE_SCHEDULER"), False)
    SCHEDULER_INTERVAL_MINUTES: int = int(os.getenv("SCHEDULER_INTERVAL_MINUTES", "30"))
    ENABLE_TELEGRAM_PARSING: bool = _bool(os.getenv("ENABLE_TELEGRAM_PARSING"), False)
    TELEGRAM_API_ID: int | None = Field(default=None, gt=0)
    TELEGRAM_API_HASH: SecretStr | None = None
    TELEGRAM_SESSION: SecretStr | None = None
    TELEGRAM_FETCH_LIMIT: int = Field(default=35, ge=1, le=200)
    DEMO_MODE: bool = _bool(os.getenv("DEMO_MODE"), True)
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")

    AD_REDIRECT_TARGETS: dict[BillboardId, AdTarget] = Field(default_factory=dict)

    # --- Security & Rate Limiting (Brute-force protection) ---
    AUTH_RATE_LIMIT_ENABLED: bool = _bool(os.getenv("AUTH_RATE_LIMIT_ENABLED"), True)
    AUTH_MAX_FAILED_ATTEMPTS: int = int(os.getenv("AUTH_MAX_FAILED_ATTEMPTS", "5"))
    AUTH_LOCKOUT_SECONDS: int = int(os.getenv("AUTH_LOCKOUT_SECONDS", "300"))
    AUTH_ATTEMPT_WINDOW_SECONDS: int = int(os.getenv("AUTH_ATTEMPT_WINDOW_SECONDS", "300"))

    # --- Crawler ---
    DEFAULT_PARSE_TIMEOUT: int = int(os.getenv("DEFAULT_PARSE_TIMEOUT", "10"))
    MAX_TEXT_LENGTH: int = int(os.getenv("MAX_TEXT_LENGTH", "20000"))

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def model_post_init(self, __context) -> None:
        if not self.DEMO_MODE and (len(self.SECRET_KEY.encode()) < 32 or self.SECRET_KEY in {
            "pulsenews-dev-secret-key-change-me-in-production-2026",
            "pulsenews-compose-secret-change-me-2026",
            "pulsenews-cloud-production-secret-2026",
            "change-me-to-a-long-random-string",
        }):
            raise RuntimeError("Set a private SECRET_KEY of at least 32 bytes for production")
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite:///{self.DB_PATH}"
        self.ASYNC_DATABASE_URL = self.DATABASE_URL.replace("sqlite:///", "sqlite+aiosqlite:///", 1)

    @property
    def cors_origins(self) -> list[str]:
        raw = (self.CORS_ORIGINS or "*").strip()
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]


settings = Settings()
