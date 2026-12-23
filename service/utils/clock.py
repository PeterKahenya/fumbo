"""The clock people read, for grouping by day and for greetings."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

LOCAL_TIMEZONE = "Africa/Nairobi"  # East Africa Time, which the whole interface shows


def today() -> date:
    """Return the date where Fumbo is used."""
    return datetime.now(UTC).astimezone(ZoneInfo(LOCAL_TIMEZONE)).date()
