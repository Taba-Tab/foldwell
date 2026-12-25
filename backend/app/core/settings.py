"""All settings come from environment variables or from the .env file in the project root."""

import hashlib
import hmac
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # One address per database role. The roles are explained in docs/architecture.md under "Two walls between customers".
    # Empty: made from the address of the owner, with a password that is made from the secret key. A host hands out only one address.
    database_owner_url: SecretStr
    database_app_url: SecretStr = SecretStr("")
    database_portal_url: SecretStr = SecretStr("")
    database_cleaner_url: SecretStr = SecretStr("")
    # Tests put the name of their own database here, so that nobody has to write four more addresses.
    database_name: str = ""
    pool_size: int = 15

    secret_key: SecretStr
    site_url: str = "http://127.0.0.1:8055"
    allowed_origins: list[str] = ["http://127.0.0.1:8055", "http://localhost:8055", "http://127.0.0.1:5195"]
    cookie_secure: bool = False
    trust_proxy: bool = False
    list_in_search: bool = False

    # Demo: private copies, tour and proof page. Off: one real company.
    demo_mode: bool = True
    demo_copy_hours: int = 24
    demo_copies_total: int = 100
    demo_copies_per_visitor: int = 3
    # Lets tests move the clock of their own copy. Never switch this on for a public server.
    allow_test_clock: bool = False

    # Outside services. The defaults are the local versions, so nothing can cost money by accident.
    payment_provider: Literal["simulator", "stripe"] = "simulator"
    stripe_secret_key: SecretStr = SecretStr("")
    stripe_webhook_secret: SecretStr = SecretStr("")
    ai_provider: Literal["rules", "claude"] = "rules"
    # Empty: the package looks for the login of "ant auth login" or for an environment variable with this name.
    anthropic_api_key: SecretStr = SecretStr("")
    ai_model: str = "claude-opus-5-6"
    ai_monthly_limit_usd: float = 10.0
    ai_timeout_seconds: float = 40.0
    email_provider: Literal["outbox", "smtp"] = "outbox"
    email_from: str = "Foldwell <hello@example.com>"
    smtp_host: str = "127.0.0.1"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = True

    files_folder: Path = ROOT / ".files"
    frontend_dist: Path = ROOT / "frontend" / "dist"
    vite_dev_url: str = ""
    worker: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Limits per visitor and hour
    limit_sign_ins: int = 20
    limit_links: int = 8
    limit_messages: int = 20
    limit_plans: int = 240
    limit_saved_plans: int = 60
    limit_bookings: int = 30
    limit_uploads: int = 60
    limit_questions: int = 30
    limit_proof_runs: int = 24
    limit_proof_runs_total: int = 240

    @field_validator("database_owner_url", "database_app_url", "database_portal_url", "database_cleaner_url", mode="before")
    @classmethod
    def name_the_driver(cls, url: object) -> object:
        """Hosting companies hand out addresses without the name of the Python driver."""
        for start in ("postgres://", "postgresql://"):
            if isinstance(url, str) and url.startswith(start):
                return "postgresql+psycopg://" + url.removeprefix(start)
        return url

    @model_validator(mode="after")
    def fill_addresses(self) -> Settings:
        owner = make_url(self.database_owner_url.get_secret_value())
        for role in ("app", "portal", "cleaner"):
            if not getattr(self, f"database_{role}_url").get_secret_value():
                password = hmac.new(self.secret_key.get_secret_value().encode(), f"database role {role}".encode(), hashlib.sha256).hexdigest()
                url = owner.set(username=f"foldwell_{role}", password=password)
                setattr(self, f"database_{role}_url", SecretStr(url.render_as_string(hide_password=False)))
        return self

    @model_validator(mode="after")
    def refuse_real_money(self) -> Settings:
        """This is a demo. It must never be able to move real money."""
        key = self.stripe_secret_key.get_secret_value()
        if key.startswith(("sk_live_", "rk_live_")):
            raise ValueError("STRIPE_SECRET_KEY is a live key. This application only starts with test keys (sk_test_...).")
        if self.payment_provider == "stripe" and not (key.startswith(("sk_test_", "rk_test_")) and self.stripe_webhook_secret.get_secret_value()):
            raise ValueError("PAYMENT_PROVIDER=stripe needs STRIPE_SECRET_KEY (sk_test_...) and STRIPE_WEBHOOK_SECRET (whsec_...).")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
