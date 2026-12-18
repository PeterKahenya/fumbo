"""Smoke tests for the project environment: the right Python, and the stack installed."""

import importlib
import sys

import pytest

STACK = [
    "celery",
    "redis",
    "langchain",
    "langgraph",
    "langgraph.checkpoint.postgres",
    "sqlalchemy",
    "psycopg",
    "pydantic",
    "pydantic_settings",
    "jsonpatch",
    "sqlglot",
    "httpx",
    "croniter",
    "docling",
]


def test_runs_on_python_3_13() -> None:
    assert sys.version_info[:2] == (3, 13)


@pytest.mark.parametrize("module", STACK)
def test_the_stack_is_installed(module: str) -> None:
    importlib.import_module(module)
