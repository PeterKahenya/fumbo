"""SQL that is kept: named by ID, and checked again for whoever sees it (architecture §6.5)."""

from collections.abc import Sequence
from uuid import UUID, uuid4

import pytest

from errors import ApiError
from models import DataColumn, DataTable
from utils.sql_queries import keep_sql, prepare_sql


def _table(name: str, *columns: str) -> tuple[DataTable, Sequence[DataColumn]]:
    return DataTable(id=uuid4(), name=name, title=name.capitalize()), [
        DataColumn(
            id=uuid4(),
            name=column,
            title=f"The {column}",
            description="",
            json_type="number" if column == "rate" else "string",
            format=None,
            sql_type="NUMERIC(12,4)" if column == "rate" else "TEXT",
            nullable=True,
            is_primary_key=False,
        )
        for column in columns
    ]


def _renamed(
    table: DataTable, columns: Sequence[DataColumn]
) -> tuple[DataTable, Sequence[DataColumn]]:
    new, new_columns = _table(f"new_{table.name}", *(f"new_{c.name}" for c in columns))
    new.id = table.id
    for new_column, column in zip(new_columns, columns, strict=True):
        new_column.id = column.id
    return new, new_columns


RATES = _table("rates", "day", "currency", "rate")
CURRENCIES = _table("currencies", "code", "name")
type Described = dict[UUID, tuple[DataTable, Sequence[DataColumn]]]
ALL: Described = {RATES[0].id: RATES, CURRENCIES[0].id: CURRENCIES}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM rates",
        "SELECT c.name, avg(r.rate) AS mean FROM rates r JOIN currencies c ON c.code = r.currency"
        " GROUP BY c.name ORDER BY mean DESC",
        "WITH latest AS (SELECT max(day) AS day FROM rates)"
        " SELECT r.currency, r.rate FROM rates r JOIN latest l ON l.day = r.day",
        "SELECT name FROM currencies c WHERE EXISTS (SELECT 1 FROM rates WHERE currency = c.code)",
        "SELECT code FROM currencies UNION SELECT currency FROM rates",
    ],
)
def test_kept_sql_names_nothing_and_survives_renames(sql: str) -> None:
    kept = keep_sql(sql, ALL)

    for name in ("rates", "currencies"):
        assert f'"data"."{name}"' not in kept.sql
    before = prepare_sql(kept, ALL)
    renamed: Described = {id: _renamed(*described) for id, described in ALL.items()}
    after = prepare_sql(kept, renamed)

    assert "new_" in after.sql
    assert len(after.columns) == len(before.columns) == len(kept.titles)


def test_the_tables_of_kept_sql_are_known() -> None:
    assert keep_sql("SELECT code FROM currencies", ALL).table_ids == [CURRENCIES[0].id]


def test_columns_are_called_what_people_call_them() -> None:
    kept = keep_sql("SELECT currency, rate, avg(rate) OVER () AS mean_rate, 1 FROM rates", ALL)

    columns = prepare_sql(kept, ALL).columns

    assert [(c.title, c.decimals) for c in columns[:3]] == [
        ("The currency", None),
        ("The rate", 4),
        ("Mean rate", None),
    ]
    assert columns[3].title == "Value"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT _run_id FROM rates",
        "SELECT r FROM rates r",
        "SELECT (r)._run_id FROM rates r",
        "SELECT count(r) FROM rates r",
        "SELECT max(x) FROM rates AS r(x)",
        "SELECT x FROM rates AS r(a, b, c, d, x)",
        "SELECT day FROM rates ORDER BY _source_section",
        "SELECT day FROM rates r ORDER BY r",
        "SELECT day FROM rates NATURAL JOIN currencies",
        "SELECT ctid FROM rates",
        "SELECT tableoid FROM rates",
        "SELECT xmin FROM rates",
        "SELECT nothing FROM rates",
        "SELECT * FROM pg_stats",
        "SELECT query_to_xml('SELECT 1', true, true, '')",
        "UPDATE rates SET rate = 0",
        "not sql at all (",
        "",
    ],
)
def test_only_the_columns_people_see_can_be_read(sql: str) -> None:
    with pytest.raises(ApiError) as refused:
        keep_sql(sql, ALL)
    assert (refused.value.status, refused.value.code) == (422, "bad_query")


def test_kept_sql_is_refused_to_someone_who_cannot_see_a_table() -> None:
    kept = keep_sql("SELECT day FROM rates JOIN currencies ON code = currency", ALL)

    with pytest.raises(ApiError) as refused:
        prepare_sql(kept, {RATES[0].id: RATES})
    assert refused.value.status == 404


def test_kept_sql_with_a_column_that_is_gone_says_so() -> None:
    kept = keep_sql("SELECT day FROM rates", ALL)

    with pytest.raises(ApiError) as refused:
        prepare_sql(kept, {RATES[0].id: (RATES[0], RATES[1][1:])})
    assert refused.value.code == "column_gone"


def test_kept_sql_that_names_a_table_is_refused() -> None:
    """Else nobody would know which tables it reads."""
    kept = keep_sql("SELECT day FROM rates", ALL)
    changed = kept.model_copy(update={"sql": "SELECT day FROM data.rates"})

    with pytest.raises(ApiError):
        prepare_sql(changed, ALL)


@pytest.mark.parametrize(
    "change",
    [
        {"table_ids": []},
        {"table_ids": [RATES[0].id, CURRENCIES[0].id]},
        {"titles": [None, None]},
        {"sql": "SELECT ("},
    ],
)
def test_kept_sql_has_to_match_what_it_says_about_itself(change: dict[str, object]) -> None:
    """The tables it says it reads decide who sees the title of its chart."""
    kept = keep_sql("SELECT day FROM rates", ALL)

    with pytest.raises(ApiError) as refused:
        prepare_sql(kept.model_copy(update=change), ALL)
    assert refused.value.code == "bad_query"


@pytest.mark.parametrize(
    "sql",
    [
        # Each name stands for two of the one before it.
        "SELECT rate AS a0, "
        + ", ".join(f"a{n} + a{n} AS a{n + 1}" for n in range(200))
        + " FROM rates",
        # Each step has twice the columns of the one before it.
        "WITH s0 AS (SELECT * FROM rates), "
        + ", ".join(f"s{n + 1} AS (SELECT *, * FROM s{n})" for n in range(100))
        + " SELECT * FROM s100",
        "SELECT " + "(" * 4000 + "1" + ")" * 4000,
        "SELECT day FROM rates WHERE rate IN (" + "1, " * 5000 + "1)",
    ],
    ids=["names", "stars", "brackets", "length"],
)
def test_a_query_that_would_grow_without_end_is_refused(sql: str) -> None:
    with pytest.raises(ApiError) as refused:
        keep_sql(sql, ALL)
    assert refused.value.code == "bad_query"


def test_a_result_can_be_grouped_and_ordered_by_its_name() -> None:
    kept = keep_sql(
        "SELECT date_trunc('month', day) AS month, count(*) FROM rates GROUP BY month"
        " ORDER BY month",
        ALL,
    )

    assert [column.title for column in prepare_sql(kept, ALL).columns] == ["Month", "Value"]
