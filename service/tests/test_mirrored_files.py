"""Files the agent and the service each have a copy of stay the same (architecture §3)."""

import pytest

from tests.conftest import REPO_ROOT


@pytest.mark.parametrize(
    ("service", "agent"),
    [
        ("assistant/model.py", "graph/model.py"),
        ("sql_guard.py", "sql_guard.py"),
        ("tests/test_sql_check.py", "tests/test_sql_check.py"),
        ("tests/fixtures/sql_check_cases.json", "tests/fixtures/sql_check_cases.json"),
    ],
)
def test_both_copies_are_the_same(service: str, agent: str) -> None:
    ours = (REPO_ROOT / "service" / service).read_text()
    theirs = (REPO_ROOT / "agent" / agent).read_text()

    assert ours == theirs, f"service/{service} and agent/{agent} differ. Change both."
