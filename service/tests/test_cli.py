"""The commands run beside the service (architecture §6.1)."""

from pathlib import Path

import pytest

from cli import main
from security import verify_password
from tests.conftest import Connection, database_url
from tests.factories import value_of

PASSWORD = "correct horse battery staple"


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, postgresql: Connection) -> pytest.MonkeyPatch:
    monkeypatch.setenv("MIGRATION_DATABASE_URL", database_url(postgresql, "fumbo_owner"))
    monkeypatch.setenv("SUPERUSER_EMAIL", "Jane@Example.com")
    monkeypatch.setenv("SUPERUSER_PASSWORD", PASSWORD)
    return monkeypatch


def _users(postgresql: Connection) -> list[tuple[str, str, str]]:
    postgresql.rollback()
    return postgresql.execute(
        "SELECT email, role::text, password_hash FROM management.users"
    ).fetchall()


@pytest.mark.usefixtures("environment", "restore_root_logging")
def test_bootstrap_creates_the_superuser(postgresql: Connection) -> None:
    main(["bootstrap"])

    [(email, role, password_hash)] = _users(postgresql)
    assert (email, role) == ("jane@example.com", "superuser")
    assert verify_password(PASSWORD, password_hash)


@pytest.mark.usefixtures("restore_root_logging")
def test_bootstrap_changes_nothing_the_second_time(
    environment: pytest.MonkeyPatch, postgresql: Connection
) -> None:
    main(["bootstrap"])
    before = _users(postgresql)

    environment.setenv("SUPERUSER_EMAIL", "someone.else@example.com")
    environment.setenv("SUPERUSER_PASSWORD", "another long password")
    main(["bootstrap"])

    assert _users(postgresql) == before


@pytest.mark.usefixtures("restore_root_logging")
def test_bootstrap_needs_no_credentials_once_there_is_a_superuser(
    environment: pytest.MonkeyPatch,
) -> None:
    main(["bootstrap"])
    environment.setenv("SUPERUSER_EMAIL", "")
    environment.delenv("SUPERUSER_PASSWORD")

    main(["bootstrap"])


@pytest.mark.usefixtures("restore_root_logging")
@pytest.mark.parametrize(
    ("email", "password", "named"),
    [
        ("", PASSWORD, "SUPERUSER_EMAIL"),
        ("jane@example.com", "", "SUPERUSER_PASSWORD"),
        ("not an email", PASSWORD, "SUPERUSER_EMAIL"),
        ("jane@example.com", "hunter2", "SUPERUSER_PASSWORD"),
    ],
)
def test_bootstrap_stops_and_names_what_is_missing_or_wrong(
    environment: pytest.MonkeyPatch,
    postgresql: Connection,
    capsys: pytest.CaptureFixture[str],
    email: str,
    password: str,
    named: str,
) -> None:
    environment.setenv("SUPERUSER_EMAIL", email)
    environment.setenv("SUPERUSER_PASSWORD", password)

    with pytest.raises(SystemExit) as stopped:
        main(["bootstrap"])

    output = capsys.readouterr().out
    assert stopped.value.code == 1
    assert named in output
    assert "hunter2" not in output
    assert _users(postgresql) == []


@pytest.mark.usefixtures("environment", "restore_root_logging")
def test_bootstrap_says_so_when_the_email_belongs_to_someone_else(
    postgresql: Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    postgresql.execute(
        "INSERT INTO management.users (email, password_hash) VALUES ('jane@example.com', 'x')"
    )
    postgresql.commit()

    with pytest.raises(SystemExit):
        main(["bootstrap"])

    assert "already belongs to another user" in capsys.readouterr().out


@pytest.fixture
def seeding(
    environment: pytest.MonkeyPatch, postgresql: Connection, files_root: Path
) -> pytest.MonkeyPatch:
    environment.setenv("ENVIRONMENT", "development")
    environment.setenv("AGENT_DATABASE_URL", database_url(postgresql, "fumbo_agent"))
    environment.setenv("FILES_ROOT", str(files_root))
    environment.setenv("SEED_PASSWORD", PASSWORD)
    return environment


@pytest.mark.usefixtures("seeding", "restore_root_logging")
def test_seed_fills_a_new_fumbo_and_keeps_its_superuser(postgresql: Connection) -> None:
    main(["bootstrap"])

    main(["seed"])

    superusers = [email for email, role, _ in _users(postgresql) if role == "superuser"]
    assert superusers == ["jane@example.com"]
    assert value_of(postgresql, "SELECT count(*) FROM data.exchange_rates") > 0


@pytest.mark.usefixtures("restore_root_logging")
def test_seed_is_refused_in_production_and_in_a_fumbo_in_use(
    seeding: pytest.MonkeyPatch, postgresql: Connection
) -> None:
    seeding.setenv("ENVIRONMENT", "production")
    with pytest.raises(SystemExit):
        main(["seed"])
    assert _users(postgresql) == []

    seeding.setenv("ENVIRONMENT", "development")
    main(["seed"])
    before = _users(postgresql)
    with pytest.raises(SystemExit):
        main(["seed"])
    assert _users(postgresql) == before
