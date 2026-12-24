"""Settings, read from environment variables.

Nothing in this module is ever written to disk, logged or returned by an endpoint.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "local" turns on conveniences for development, such as the interactive API docs
    # and non-secure cookies on plain http. Any other value is a deployed service.
    environment: str = "local"

    # The client's payment provider. In Compose it is a service named "payments".
    payments_base_url: str = "http://payments:9000"

    # Pays approved refunds in the background. Tests turn it off and step it by hand.
    payout_worker: bool = True

    # How often the monitor looks for problems, in seconds. Zero turns it off.
    monitor_seconds: float = Field(default=30.0, ge=0)
    # Optional. New alerts are also posted here as {"text": ...}, which Slack and others take.
    alert_webhook_url: str = Field(default="", repr=False)

    # PostgreSQL. Compose builds this from POSTGRES_*; nothing here is logged.
    database_url: str = ""

    # The first start creates one approver per brand and one for the group with this
    # password, hashed before it is stored. Empty means the accounts cannot log in.
    approver_seed_password: str = ""

    # Empty: the webhook takes any message, as the brief's sample events need. Set: every
    # message must be signed with it (app/api/webhook.py).
    webhook_secret: str = Field(default="", repr=False)

    # Where the client's data pack is. Empty means the repository's data/ directory.
    data_dir: str = ""

    # Delivery (section 3.5 of the plan): how long a message waits for a missing
    # predecessor, and how long a message may hold a conversation while being decided.
    order_grace_seconds: float = Field(default=3.0, gt=0)
    processing_lease_seconds: float = Field(default=30.0, gt=0)

    # The models. A provider with no key is skipped; with neither, the rules answer alone.
    # A photo and a text, each with a second model to fall back on, are four calls. At this
    # limit they still end before the processing lease does.
    gemini_api_key: str = Field(default="", repr=False)
    openrouter_api_key: str = Field(default="", repr=False)
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    openrouter_base_url: str = "https://openrouter.ai"
    # Past either limit a message is still answered, by the rules and templates alone.
    model_daily_budget_usd: float = Field(default=10.0, ge=0)
    model_calls_per_sender_minute: int = Field(default=20, ge=0)
    voice_timeout_seconds: float = Field(default=8.0, gt=0, le=9)
    model_timeout_seconds: float = Field(default=6.0, gt=0, le=9)

    # How long an approver stays signed in.
    session_hours: int = Field(default=12, ge=1, le=168)


@lru_cache
def get_settings() -> Settings:
    return Settings()
