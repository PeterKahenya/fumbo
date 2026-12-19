"""Loading the agent's settings from the environment."""

from pathlib import Path

import pytest

from config import ConfigurationError, load_settings
from tests.conftest import TEST_ENVIRONMENT


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name, value in TEST_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_settings_are_read_from_the_environment(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("EXTRACTION_MODEL", "openai:gpt-5.6-luna")

    settings = load_settings()

    assert settings.environment == "test"
    assert settings.extraction_model == "openai:gpt-5.6-luna"
    assert settings.files_root == Path("/srv/fumbo/files")
    assert str(settings.agent_database_url).startswith("postgresql+psycopg://fumbo_agent@")


def test_missing_settings_stop_start_up_and_are_named(environment: pytest.MonkeyPatch) -> None:
    environment.delenv("AGENT_DATABASE_URL")
    environment.delenv("REDIS_URL")

    with pytest.raises(ConfigurationError, match="Missing settings: AGENT_DATABASE_URL, REDIS_URL"):
        load_settings()


def test_an_unknown_environment_is_refused(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("ENVIRONMENT", "staging")

    with pytest.raises(ConfigurationError, match="ENVIRONMENT"):
        load_settings()


def test_a_database_url_that_is_not_postgresql_is_refused(
    environment: pytest.MonkeyPatch,
) -> None:
    environment.setenv("AGENT_DATABASE_URL", "mysql://agent@localhost/fumbo")

    with pytest.raises(ConfigurationError, match="AGENT_DATABASE_URL"):
        load_settings()


def test_an_invalid_setting_never_shows_its_value(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("AGENT_DATABASE_URL", "mysql://fumbo_agent:S3cretPassw0rd@db/fumbo")

    with pytest.raises(ConfigurationError) as caught:
        load_settings()

    assert "S3cretPassw0rd" not in str(caught.value)
    assert "S3cretPassw0rd" not in str(caught.value.__cause__)


def test_empty_smtp_login_settings_mean_no_login(environment: pytest.MonkeyPatch) -> None:
    environment.setenv("SMTP_USERNAME", "")
    environment.setenv("SMTP_PASSWORD", "")

    settings = load_settings()

    assert settings.smtp_username is None
    assert settings.smtp_password is None
