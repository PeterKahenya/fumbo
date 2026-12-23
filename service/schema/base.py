"""What request bodies share."""

import re
from typing import Annotated, Any, ClassVar

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

MAX_LINE_CHARS = 200
MAX_PROSE_CHARS = 20_000  # special instructions go into the model's prompt
MAX_PAGE_SIZE = 100

_UNSTORABLE_RE = re.compile("[\0\ud800-\udfff]")
_LINE_BREAK_RE = re.compile(r"[\r\n]")


def check_storable(text: str) -> str:
    """Return text that PostgreSQL can store.

    Raises:
        ValueError: If it has a zero byte or half a character.
    """
    if _UNSTORABLE_RE.search(text):
        raise ValueError("Use only characters you can type.")
    return text


def check_line(text: str) -> str:
    """Return text that is one line and says something.

    Raises:
        ValueError: If it's empty, has line breaks, or can't be stored.
    """
    if not text:
        raise ValueError("Fill this in.")
    if _LINE_BREAK_RE.search(text):
        raise ValueError("Keep this on one line.")
    return check_storable(text)


type Line = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=MAX_LINE_CHARS),
    AfterValidator(check_line),
]
"""A name or title: one line that says something."""

type Prose = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=MAX_PROSE_CHARS),
    AfterValidator(check_storable),
]
"""Any text PostgreSQL can store. It may be empty."""

type PageSize = Annotated[int, Field(ge=1, le=MAX_PAGE_SIZE)]


class Body(BaseModel):
    """A request body. A field Fumbo doesn't know is refused, not ignored."""

    model_config = ConfigDict(extra="forbid")


class Change(Body):
    """A request to change some fields. A field left out keeps its value."""

    CAN_BE_EMPTIED: ClassVar[frozenset[str]] = frozenset()
    """The fields that null empties. For the others it's a mistake."""

    @field_validator("*", mode="before")
    @classmethod
    def _refuse_null(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None and info.field_name not in cls.CAN_BE_EMPTIED:
            raise ValueError("Give a value, or leave this out to keep it as it is.")
        return value

    def changes(self) -> dict[str, Any]:
        """Return only the fields that were sent."""
        return self.model_dump(exclude_unset=True)
