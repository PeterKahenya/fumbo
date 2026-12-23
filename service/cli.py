"""Commands run beside the service: `python cli.py bootstrap`, and `seed` for development."""

import argparse
import logging
from collections.abc import Sequence

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from config import BootstrapSettings, ConfigurationError, SeedSettings, load_settings
from logs import configure_logging
from models import User
from security import hash_password
from seed import SeedError, build_world

logger = logging.getLogger(__name__)


def bootstrap(settings: BootstrapSettings) -> None:
    """Create the superuser if there is none. The migrate step runs it at every release.

    Args:
        settings: Where the database is, and the superuser's email and first password.

    Raises:
        ConfigurationError: If there is no superuser and one can't be created.
    """
    engine = create_engine(str(settings.migration_database_url), hide_parameters=True)
    has_superuser = select(User.id).where(User.role == "superuser")
    try:
        with Session(engine) as session, session.begin():
            if session.scalar(has_superuser) is not None:
                return
            if settings.superuser_email is None or settings.superuser_password is None:
                raise ConfigurationError(
                    "There is no superuser yet. Set SUPERUSER_EMAIL and SUPERUSER_PASSWORD."
                )
            password = settings.superuser_password.get_secret_value()
            # Two releases may do this at once: the second waits here, then does nothing.
            session.execute(
                insert(User)
                .values(
                    email=settings.superuser_email,
                    password_hash=hash_password(password),
                    role="superuser",
                )
                .on_conflict_do_nothing()
            )
            if session.scalar(has_superuser) is None:
                raise ConfigurationError("SUPERUSER_EMAIL already belongs to another user.")
        logger.info("Created the superuser")
    finally:
        engine.dispose()


def seed(settings: SeedSettings) -> None:
    """Fill an empty Fumbo with the seed world, for development and end-to-end runs.

    Args:
        settings: Where the database and the files are, and everyone's password.

    Raises:
        ConfigurationError: In production.
        SeedError: If Fumbo is already in use.
    """
    if settings.environment == "production":
        raise ConfigurationError("The seed world is made up, so it can't be built in production.")
    build_world(
        owner_url=str(settings.migration_database_url),
        agent_url=str(settings.agent_database_url),
        files_root=settings.files_root,
        password_hash=hash_password(settings.seed_password.get_secret_value()),
    )
    logger.info("Built the seed world")


def main(arguments: Sequence[str] | None = None) -> None:
    """Run the command named on the command line.

    Args:
        arguments: The command line, without the program's name. Read from the process
            when left out.

    Raises:
        SystemExit: With status 1 if the command can't be done.
    """
    parser = argparse.ArgumentParser(prog="cli.py", description="Fumbo's service commands.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bootstrap", help="create the superuser if there is none")
    commands.add_parser("seed", help="fill an empty Fumbo with made-up tasks, runs and data")
    command = parser.parse_args(arguments).command
    configure_logging()
    try:
        if command == "seed":
            seed(load_settings(SeedSettings))
        else:
            bootstrap(load_settings(BootstrapSettings))
    except (ConfigurationError, SeedError) as e:
        logger.critical("%s", e)
        raise SystemExit(1) from e


if __name__ == "__main__":
    main()
