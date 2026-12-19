"""The agent's settings, read from the environment (architecture §8)."""

from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, PostgresDsn, RedisDsn, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

type Environment = Literal["development", "test", "production"]


class ConfigurationError(RuntimeError):
    """The agent can't start because a setting is missing or wrong."""


class Settings(BaseSettings):
    """Everything the agent worker and beat read from the environment.

    Each field is read from the environment variable of the same name in capitals,
    for example `agent_database_url` from `AGENT_DATABASE_URL`.
    """

    # A database URL carries its password, so a rejected value must never be echoed.
    model_config = SettingsConfigDict(frozen=True, hide_input_in_errors=True)

    environment: Environment
    """`development`, `test` or `production`. Scripted `fake:` models are refused in production."""

    agent_database_url: PostgresDsn
    """The agent's own role (`fumbo_agent`), for everything it writes."""

    reader_database_url: PostgresDsn
    """The read-only role (`fumbo_reader`), for `query_data`."""

    redis_url: RedisDsn
    """The Celery broker and the pub/sub channel for live run events."""

    extraction_model: str
    """The extraction agent's model as `provider:model`, for example `openai:gpt-5.6-luna`."""

    files_root: Path
    """The shared file storage: `watched/`, `uploads/` and `snapshots/` live under it."""

    smtp_host: str
    """The mail server notifications are sent through."""

    smtp_port: int
    """The mail server's port, for example 587, or 1025 for Mailpit in development."""

    smtp_username: str | None = None
    """The mail server's user name. Leave empty for a server that needs no login."""

    smtp_password: SecretStr | None = None
    """The mail server's password."""

    email_from: str
    """The sender address of notification emails."""

    public_base_url: AnyHttpUrl
    """Where people open Fumbo, for links in emails, for example `https://fumbo.example.com`."""

    @field_validator("smtp_username", "smtp_password", mode="before")
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        """Treat an empty variable, as `.env.example` leaves it, as not set."""
        return None if value == "" else value


def load_settings() -> Settings:
    """Read the settings from the environment.

    Returns:
        The validated settings.

    Raises:
        ConfigurationError: If a setting is missing or invalid. The message names
            every such setting by its environment variable.
    """
    try:
        return Settings()
    except ValidationError as e:
        raise ConfigurationError(_describe(e)) from e


def _describe(error: ValidationError) -> str:
    """Turn a validation error into one sentence per kind of problem, naming the variables."""
    missing = [str(e["loc"][0]).upper() for e in error.errors() if e["type"] == "missing"]
    invalid = [
        f"{str(e['loc'][0]).upper()} ({e['msg']})" for e in error.errors() if e["type"] != "missing"
    ]
    parts = ["The agent can't start."]
    if missing:
        parts.append(f"Missing settings: {', '.join(missing)}.")
    if invalid:
        parts.append(f"Invalid settings: {'; '.join(invalid)}.")
    return " ".join(parts)
