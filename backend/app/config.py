import secrets
from hashlib import sha256
from pathlib import Path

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


class Settings(DatabaseSettings, DedupSettings):
    PAYMENT_MODE: str = Field(default="test", pattern="^(test|disabled)$")
    PAYMENT_WEBHOOK_SECRET: str = Field(default="", repr=False)

    PROJECT_NAME: str = "PulseNews — агрегатор новостей"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"

    # --- Database ---
    DB_PATH: Path = BASE_DIR / "news_aggregator.db"
    DATABASE_URL: str = Field(default="", repr=False)
    REQUIRE_POSTGRES: bool = False

    # --- JWT ---
    SECRET_KEY: str = Field(default="", repr=False)
    ALGORITHM: str = "HS256"
    USE_PULSE_HEADER: bool = False  # Serverless ingress reserves Authorization for IAM.
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0, le=15)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, gt=0, le=30)

    # --- App behaviour ---
    SEED_ON_START: bool = True
    ENABLE_SCHEDULER: bool = False
    SCHEDULER_INTERVAL_MINUTES: int = 30
    ENABLE_TELEGRAM_PARSING: bool = False
    TELEGRAM_API_ID: int | None = Field(default=None, gt=0)
    TELEGRAM_API_HASH: SecretStr | None = None
    TELEGRAM_SESSION: SecretStr | None = None
    TELEGRAM_FETCH_LIMIT: int = Field(default=35, ge=1, le=200)
    DEMO_MODE: bool = True
    CORS_ORIGINS: str = ""

    AD_REDIRECT_TARGETS: dict[BillboardId, AdTarget] = Field(default_factory=dict)

    # --- Security & Rate Limiting (Brute-force protection) ---
    AUTH_RATE_LIMIT_ENABLED: bool = True
    AUTH_MAX_FAILED_ATTEMPTS: int = 5
    AUTH_LOCKOUT_SECONDS: int = 300
    AUTH_ATTEMPT_WINDOW_SECONDS: int = 300
    API_RATE_LIMIT_ENABLED: bool = True
    FEED_CACHE_TTL_SECONDS: int = Field(default=0, ge=0, le=60)

    # --- Crawler ---
    DEFAULT_PARSE_TIMEOUT: int = 10
    MAX_TEXT_LENGTH: int = 20000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)

    def model_post_init(self, __context) -> None:
        if self.DEMO_MODE and not self.SECRET_KEY:
            self.SECRET_KEY = secrets.token_urlsafe(48)
        key = self.SECRET_KEY.encode()
        if not self.DEMO_MODE and (len(key) < 32 or sha256(key).hexdigest() in KNOWN_INSECURE_KEY_HASHES):
            raise RuntimeError("Set a private SECRET_KEY of at least 32 bytes for production")
        if self.REQUIRE_POSTGRES and not self.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
            raise RuntimeError("Set a PostgreSQL DATABASE_URL when REQUIRE_POSTGRES is enabled")
        if self.DEMO_MODE and self.REQUIRE_POSTGRES:
            # Demo seeding creates accounts with public passwords; never do that on a server database.
            raise RuntimeError("Disable DEMO_MODE for a PostgreSQL deployment")
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite:///{self.DB_PATH}"

    @property
    def cors_origins(self) -> list[str]:
        raw = self.CORS_ORIGINS.strip()
        if raw == "*":
            return ["*"]
        return [item.strip() for item in raw.split(",") if item.strip()]


settings = Settings()
