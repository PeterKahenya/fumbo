"""Pages of a list that is read a part at a time."""

from collections.abc import Sequence


def cut_page[T](rows: Sequence[T], limit: int) -> tuple[Sequence[T], bool]:
    """Cut rows that were read with one more than `limit`, which tells whether there are more.

    Returns:
        The page, and whether another follows it.
    """
    return rows[:limit], len(rows) > limit
