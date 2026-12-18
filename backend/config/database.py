from pydantic import Field
from pydantic_settings import BaseSettings


class DatabaseSettings(BaseSettings):
    DB_TIMEOUT: int = Field(default=3, gt=0)
    POOL_SIZE: int = Field(default=5, gt=0)
    POOL_RECYCLE: int = Field(default=1800, gt=0)
    RECONNECT_BACKOFF: float = Field(default=0.5, gt=0, le=30)
