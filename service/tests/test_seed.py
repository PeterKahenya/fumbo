"""The seed world is what real runs would have left behind (plan §2.7)."""

from pathlib import Path

import pytest

from seed import SeedError, World, build_world
from tests.conftest import PASSWORD_HASH, Connection, database_url
from tests.factories import value_of


@pytest.mark.usefixtures("world")
def test_every_stored_row_names_its_run_and_section(postgresql: Connection) -> None:
    for table in ("currencies", "exchange_rates", "treasury_bill_auctions", "domestic_debt"):
        unexplained = value_of(
            postgresql,
            f"SELECT count(*) FROM data.{table} AS t LEFT JOIN management.runs AS r"
            " ON r.id = t._run_id WHERE r.source_id IS NULL OR t._source_section IS NULL",
        )
        assert unexplained == 0


def test_the_tables_belong_to_the_agent(postgresql: Connection, world: World) -> None:
    owners = postgresql.execute(
        "SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'data'"
    ).fetchall()

    assert owners == [("fumbo_agent",)]
    assert world.tables["exchange_rates"].rows == value_of(
        postgresql, "SELECT count(*) FROM data.exchange_rates"
    )


@pytest.mark.usefixtures("world")
def test_a_fumbo_in_use_is_left_alone(postgresql: Connection, tmp_path: Path) -> None:
    with pytest.raises(SeedError, match="empty"):
        build_world(
            owner_url=database_url(postgresql, "fumbo_owner"),
            agent_url=database_url(postgresql, "fumbo_agent"),
            files_root=tmp_path,
            password_hash=PASSWORD_HASH,
        )
