from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings


class DedupSettings(BaseSettings):
    DEDUP_MODE: Literal["apply", "dry-run", "off"] = "apply"
    DEDUP_SIMILARITY_THRESHOLD: float = Field(default=0.85, gt=0, le=1)
    DEDUP_WINDOW_HOURS: int = Field(default=168, ge=1, le=24 * 365)
    DEDUP_MAX_CANDIDATES: int = Field(default=200, ge=1, le=2000)
