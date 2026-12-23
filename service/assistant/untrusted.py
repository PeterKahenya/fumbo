"""Marking what came from documents, so a model can't take it for instructions (§6.5)."""

import re
import secrets

_TAG_LIKE_RE = re.compile(r"<(?=\s*/?\s*data\b)", re.IGNORECASE)


def as_data(text: str) -> str:
    """Put text in a tag that nothing in the text can close.

    The tag gets a random suffix, and anything that looks like such a tag is escaped.
    """
    tag = f"data-{secrets.token_hex(4)}"
    return f"<{tag}>\n{_TAG_LIKE_RE.sub('&lt;', text)}\n</{tag}>"
