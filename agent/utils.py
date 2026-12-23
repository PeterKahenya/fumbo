"""Making text from a model or a document fit to store."""

import re
from typing import Any, cast

_UNSTORABLE_RE = re.compile("[\0\ud800-\udfff]")


def storable[T](value: T) -> T:
    """Return JSON-like data without the characters that PostgreSQL can't store in text.

    Those are NUL and halves of surrogate pairs. Neither means anything, but text taken
    from a damaged document can hold them, also in what a language model copies from it.
    """
    cleaned: Any = value
    if isinstance(value, str):
        cleaned = _UNSTORABLE_RE.sub("", value)
    elif isinstance(value, list):
        cleaned = [storable(item) for item in value]
    elif isinstance(value, dict):
        cleaned = {storable(key): storable(item) for key, item in value.items()}
    return cast("T", cleaned)
