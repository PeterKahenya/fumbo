"""Wrap source text for the model so it can't pass for instructions (architecture §5.4).

Everything from a source goes inside a tag with a suffix chosen at random for the
run, and anything in the source that looks like such a tag is escaped, so a source
can neither close the tag nor open one of its own.
"""

import re

from sources import SourceError
from sources.convert import Section

_TAG_LIKE_RE = re.compile(r"<(?=\s*/?\s*source\b)", re.IGNORECASE)


class SourceWrapper:
    """Presents one run's source to its model."""

    def __init__(self, sections: list[Section], suffix: str) -> None:
        """Take the source's sections and the run's random tag suffix."""
        self._sections = sections
        self._tag = f"source-{suffix}"

    @property
    def tag(self) -> str:
        """The tag's name, for the prompt to refer to."""
        return self._tag

    def outline(self) -> str:
        """Return the wrapped list of sections: index, title and pages."""
        lines = [
            f"{section.index}. {section.title}{_page_note(section.pages)}"
            for section in self._sections
        ]
        return self._wrap("\n".join(lines))

    def section(self, index: int) -> str:
        """Return one section, wrapped, under its title.

        Raises:
            SourceError: If the source has no section with that index.
        """
        found = next((s for s in self._sections if s.index == index), None)
        if found is None:
            raise SourceError(
                f"The source has no section {index}; its sections are 1 to {len(self._sections)}."
            )
        heading = f"Section {index} of {len(self._sections)}: {found.title}"
        return self._wrap(f"{heading}{_page_note(found.pages)}\n\n{found.content}")

    def _wrap(self, text: str) -> str:
        return f"<{self._tag}>\n{_TAG_LIKE_RE.sub('&lt;', text)}\n</{self._tag}>"


def _page_note(pages: list[int]) -> str:
    """Write pages as `(pages 1-3, 5)`, or nothing for a source without pages."""
    if not pages:
        return ""
    ranges: list[list[int]] = []
    for page in pages:
        if ranges and page == ranges[-1][1] + 1:
            ranges[-1][1] = page
        else:
            ranges.append([page, page])
    text = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)
    return f" ({'page' if len(pages) == 1 else 'pages'} {text})"
