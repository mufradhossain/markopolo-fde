"""Settings, read from environment variables.

Nothing in this module is ever written to disk, logged or returned by an endpoint.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "local" turns on conveniences for development, such as the interactive API docs.
    environment: str = "local"

    # The client's payment provider. In Compose it is a service named "payments".
    payments_base_url: str = "http://payments:9000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
