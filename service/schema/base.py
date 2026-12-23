"""What request bodies share."""

from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class Body(BaseModel):
    """A request body. A field Fumbo doesn't know is refused, not ignored."""

    model_config = ConfigDict(extra="forbid")


class Change(Body):
    """A request to change some fields. A field left out keeps its value."""

    @field_validator("*", mode="before")
    @classmethod
    def _refuse_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Give a value, or leave this out to keep it as it is.")
        return value

    def changes(self) -> dict[str, Any]:
        """Return only the fields that were sent."""
        return self.model_dump(exclude_unset=True)
