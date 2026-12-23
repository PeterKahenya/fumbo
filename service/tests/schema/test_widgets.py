"""Widget specs: the web reads the same examples (plan F18.1)."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from schema.widgets import WidgetSpec

EXAMPLES = json.loads((Path(__file__).parents[1] / "fixtures" / "widget_specs.json").read_text())
SPECS: TypeAdapter[Any] = TypeAdapter(WidgetSpec)


@pytest.mark.parametrize("name", EXAMPLES["accepted"])
def test_a_widget_that_can_be_drawn_is_accepted(name: str) -> None:
    spec = SPECS.validate_python(EXAMPLES["accepted"][name])

    assert SPECS.validate_python(spec.model_dump(mode="json")) == spec


@pytest.mark.parametrize("name", EXAMPLES["refused"])
def test_a_widget_that_cannot_be_drawn_is_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        SPECS.validate_python(EXAMPLES["refused"][name])
