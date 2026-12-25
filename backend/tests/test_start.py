"""What the application refuses to start with, and what it works out by itself."""

from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.settings import Settings
from app.jobs.worker import Worker
from scripts import create_roles


def settings(**given: Any) -> Settings:
    known = {"database_owner_url": "postgres://boss:secret@db.example:5432/foldwell", "secret_key": "long and random"}
    return Settings(_env_file=None, **known | given)


@pytest.mark.parametrize("key", ["sk_live_example", "rk_live_example"])
@pytest.mark.parametrize("provider", ["simulator", "stripe"])
def test_a_live_payment_key_stops_the_start(key: str, provider: str) -> None:
    with pytest.raises(ValidationError, match="only starts with test keys"):
        settings(stripe_secret_key=key, stripe_webhook_secret="whsec_example", payment_provider=provider)


@pytest.mark.parametrize("given", [{}, {"stripe_secret_key": "sk_test_example"}, {"stripe_webhook_secret": "whsec_example"}])
def test_stripe_needs_both_test_values(given: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="PAYMENT_PROVIDER=stripe needs"):
        settings(payment_provider="stripe", **given)


def test_one_database_address_is_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    for role in ("APP", "PORTAL", "CLEANER"):
        monkeypatch.delenv(f"DATABASE_{role}_URL", raising=False)
    made = settings()
    urls = [make_url(getattr(made, f"database_{role}_url").get_secret_value()) for role in ("app", "portal", "cleaner")]
    assert [url.username for url in urls] == ["foldwell_app", "foldwell_portal", "foldwell_cleaner"]
    assert {(url.drivername, url.host, url.port, url.database) for url in urls} == {("postgresql+psycopg", "db.example", 5432, "foldwell")}
    assert len({url.password for url in urls} | {"secret"}) == 4
    # The same key gives the same passwords after every restart, another key gives others.
    assert settings().database_app_url == made.database_app_url != settings(secret_key="another one").database_app_url


def test_an_own_address_of_a_role_is_kept() -> None:
    assert "own-password" in settings(database_app_url="postgresql://foldwell_app:own-password@db.example/foldwell").database_app_url.get_secret_value()


def test_a_worker_that_has_just_started_does_not_look_stopped() -> None:
    worker = Worker()
    assert not worker.is_alive
    worker.start()
    assert worker.is_alive
    worker.stop()
    assert not worker.is_alive


def test_the_roles_can_be_made_again_at_every_start(capsys: pytest.CaptureFixture[str]) -> None:
    """On a server the owner is no superuser, just like here."""
    create_roles.main()
    assert capsys.readouterr().out.count("is ready.") == 3
