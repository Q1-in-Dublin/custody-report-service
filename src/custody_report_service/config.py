from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="DOC_",
        extra="ignore",  # .env is shared with docker compose (POSTGRES_PASSWORD)
    )

    log_level: str = "INFO"
    data_path: Path = Path("data/sample_holdings.csv")
    database_url: str
    storage_endpoint: str
    storage_access_key: str
    storage_secret_key: str
    storage_bucket: str = "documents"


@lru_cache
def get_settings() -> Settings:
    return Settings()
