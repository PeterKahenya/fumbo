"""Widget specs: the web reads the same examples (plan F18.1)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from schema.widgets import WIDGET_SPECS

EXAMPLES = json.loads((Path(__file__).parents[1] / "fixtures" / "widget_specs.json").read_text())


@pytest.mark.parametrize("name", EXAMPLES["accepted"])
def test_a_widget_that_can_be_drawn_is_accepted(name: str) -> None:
    spec = WIDGET_SPECS.validate_python(EXAMPLES["accepted"][name])

    assert WIDGET_SPECS.validate_python(spec.model_dump(mode="json")) == spec


@pytest.mark.parametrize("name", EXAMPLES["refused"])
def test_a_widget_that_cannot_be_drawn_is_refused(name: str) -> None:
    with pytest.raises(ValidationError):
        WIDGET_SPECS.validate_python(EXAMPLES["refused"][name])
