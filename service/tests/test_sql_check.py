"""The SQL check every model-written query passes before it runs (architecture §6.3, F9.1)."""

import json
from pathlib import Path
from typing import Any

import pytest

from sql_guard import SqlCheckError, check_sql

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parent / "fixtures" / "sql_check_cases.json").read_text()
)
ALL_TABLES = {"rates", "currencies", "secrets_ok"}


@pytest.mark.parametrize("case", CASES["accepted"], ids=lambda c: c["sql"][:60])
def test_reads_of_data_tables_are_accepted(case: dict[str, Any]) -> None:
    checked = check_sql(case["sql"], ALL_TABLES)

    if "runs" in case:
        assert checked.sql == case["runs"]
    if "tables" in case:
        assert checked.tables == case["tables"]


@pytest.mark.parametrize("case", CASES["refused"], ids=lambda c: c["sql"][:60])
def test_everything_else_is_refused_with_its_reason(case: dict[str, Any]) -> None:
    allowed = set(case.get("allowed", ALL_TABLES))

    with pytest.raises(SqlCheckError, match=case["reason"]):
        check_sql(case["sql"], allowed)


def test_every_table_is_written_into_the_data_schema() -> None:
    checked = check_sql("SELECT r.rate FROM rates r JOIN data.currencies c ON true", ALL_TABLES)

    assert "data.rates" in checked.sql
    assert "data.currencies" in checked.sql


def test_a_ctes_name_is_never_mistaken_for_a_table() -> None:
    checked = check_sql("WITH pg_stats AS (SELECT 1 AS x) SELECT x FROM pg_stats", ALL_TABLES)

    assert checked.tables == []
    assert "data.pg_stats" not in checked.sql
