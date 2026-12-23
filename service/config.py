"""The service's settings, read from the environment (architecture §8)."""

from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, PostgresDsn, RedisDsn, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from schema.auth import Email, NewPassword

type Environment = Literal["development", "test", "production"]

MIN_SECRET_CHARS = 32  # an HS256 key shorter than its hash is easier to guess


class ConfigurationError(RuntimeError):
    """The service can't start because a setting is missing or wrong."""


class Settings(BaseSettings):
    """Everything the service reads from the environment.

    Each field is read from the environment variable of the same name in capitals,
    for example `service_database_url` from `SERVICE_DATABASE_URL`.
    """

    # URLs carry passwords, so a rejected value must never be echoed.
    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True)

    environment: Environment
    """`development`, `test` or `production`. The session cookie is Secure outside development."""

    service_database_url: PostgresDsn
    """The service's own role (`fumbo_service`), for the management tables."""

    reader_database_url: PostgresDsn
    """The read-only role (`fumbo_reader`), for extracted data."""

    redis_url: RedisDsn
    """The Celery broker, live run events, and counters."""

    files_root: Path
    """The file storage shared with the agent: `watched/`, `uploads/` and `snapshots/`."""

    jwt_secret: SecretStr = Field(min_length=MIN_SECRET_CHARS)
    """Signs session cookies. Changing it signs everyone out."""

    public_base_url: AnyHttpUrl
    """Where people open Fumbo, for example `https://fumbo.example.com`."""

    assistant_model: str
    """The assistant's model as `provider:model`, for example `openai:gpt-5.6-luna`."""

    @property
    def origin(self) -> str:
        """The site's own origin, as browsers write it in the `Origin` header."""
        url = self.public_base_url
        default_port = 443 if url.scheme == "https" else 80
        port = "" if url.port in (None, default_port) else f":{url.port}"
        return f"{url.scheme}://{url.host}{port}"


class BootstrapSettings(BaseSettings):
    """What the migrate step reads from the environment.

    The superuser's email and password are only needed until there is a superuser.
    """

    # `env_ignore_empty`: .env.example leaves the superuser's settings blank.
    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True, env_ignore_empty=True)

    migration_database_url: PostgresDsn
    superuser_email: Email | None = None
    superuser_password: NewPassword | None = None


class SeedSettings(BaseSettings):
    """What `cli.py seed` reads from the environment."""

    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True, env_ignore_empty=True)

    environment: Environment
    migration_database_url: PostgresDsn
    agent_database_url: PostgresDsn
    files_root: Path
    seed_password: NewPassword
    """What everyone in the seed world signs in with."""


def load_settings[S: BaseSettings](kind: type[S]) -> S:
    """Read settings from the environment.

    Args:
        kind: Which settings, such as `Settings`.

    Returns:
        The validated settings.

    Raises:
        ConfigurationError: If a setting is missing or invalid. The message names
            every such setting by its environment variable.
    """
    try:
        return kind()
    except ValidationError as e:
        raise ConfigurationError(_describe(e)) from e


def _describe(error: ValidationError) -> str:
    """Turn a validation error into one sentence per kind of problem, naming the variables."""
    missing = [str(e["loc"][0]).upper() for e in error.errors() if e["type"] == "missing"]
    invalid = [
        f"{str(e['loc'][0]).upper()} ({e['msg']})" for e in error.errors() if e["type"] != "missing"
    ]
    parts = ["Fumbo can't start."]
    if missing:
        parts.append(f"Missing settings: {', '.join(missing)}.")
    if invalid:
        parts.append(f"Invalid settings: {'; '.join(invalid)}.")
    return " ".join(parts)
