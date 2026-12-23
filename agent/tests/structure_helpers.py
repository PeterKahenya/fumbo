"""Operations used by several structure and row tests: the §4.4 example tables."""

from typing import Any
from uuid import UUID

from crud.structure import StructureResult, change_structure
from runtime import Runtime
from schema.operations import parse_operation

CURRENCIES_TABLE: dict[str, Any] = {
    "op": "add",
    "path": "/properties/currencies",
    "value": {
        "name": "currencies",
        "title": "Currencies",
        "description": "Currencies the Central Bank of Kenya quotes.",
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "title": "Code",
                    "description": "ISO 4217 currency code.",
                    "x-nullable": False,
                    "x-primary-key": True,
                },
            },
        },
    },
}

EXCHANGE_RATES_TABLE: dict[str, Any] = {
    "op": "add",
    "path": "/properties/exchange_rates",
    "value": {
        "name": "exchange_rates",
        "title": "Exchange rates",
        "description": (
            "Daily mean exchange rates from CBK weekly bulletins, "
            "one row per currency and trading day."
        ),
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "currency": {
                    "type": "string",
                    "title": "Currency",
                    "description": "ISO 4217 currency code.",
                    "x-nullable": False,
                    "x-primary-key": True,
                    "x-references": {"table": "currencies", "column": "code"},
                },
                "observation_date": {
                    "type": "string",
                    "format": "date",
                    "title": "Date",
                    "description": "Trading day.",
                    "x-nullable": False,
                    "x-primary-key": True,
                },
                "kes_per_unit": {
                    "type": "number",
                    "title": "KES per unit",
                    "description": "Mean rate in Kenyan shillings.",
                    "x-nullable": True,
                    "x-sql-type": "NUMERIC(12,4)",
                },
            },
        },
    },
}


def apply(runtime: Runtime, run_id: UUID, tool: str, payload: dict[str, Any]) -> StructureResult:
    """Parse and apply one structure operation as `run_id`."""
    return change_structure(runtime, run_id, parse_operation(tool, payload))


def create_example_tables(runtime: Runtime, run_id: UUID) -> None:
    """Create the currencies and exchange rates tables of architecture §4.4."""
    apply(runtime, run_id, "create_table", CURRENCIES_TABLE)
    apply(runtime, run_id, "create_table", EXCHANGE_RATES_TABLE)
