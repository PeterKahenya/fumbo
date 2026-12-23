"""Loading the service's settings from the environment."""

import pytest

from config import ConfigurationError, Settings, load_settings
from tests.conftest import TEST_ENVIRONMENT


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name, value in TEST_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_settings_are_read_from_the_environment(environment: pytest.MonkeyPatch) -> None:
    settings = load_settings(Settings)

    assert settings.environment == "test"
    assert str(settings.service_database_url).startswith("postgresql+psycopg://fumbo_service@")


def test_missing_settings_stop_start_up_and_are_named(environment: pytest.MonkeyPatch) -> None:
    environment.delenv("SERVICE_DATABASE_URL")
    environment.delenv("JWT_SECRET")

    with pytest.raises(ConfigurationError, match="Missing settings: SERVICE_DATABASE_URL, JWT_SEC"):
        load_settings(Settings)


def test_a_short_session_secret_is_refused_without_showing_it(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("JWT_SECRET", "too-short")

    with pytest.raises(ConfigurationError, match="JWT_SECRET") as caught:
        load_settings(Settings)

    assert "too-short" not in str(caught.value)
    assert "too-short" not in str(caught.value.__cause__)


def test_the_sites_origin_is_its_address_without_a_path(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("PUBLIC_BASE_URL", "https://fumbo.example.com:8443/app/")

    assert load_settings(Settings).origin == "https://fumbo.example.com:8443"


def test_a_default_port_is_left_out_of_the_origin(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("PUBLIC_BASE_URL", "https://fumbo.example.com:443")

    assert load_settings(Settings).origin == "https://fumbo.example.com"
