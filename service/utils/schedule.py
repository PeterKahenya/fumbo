"""When a recurring task runs next. The agent's scheduler works it out in the same way."""

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, available_timezones

from croniter import croniter
from croniter.croniter import CroniterError

# Five plain fields. croniter also takes seconds, names such as @daily and random times.
_CRON_RE = re.compile(r"[\w*/,#-]+( +[\w*/,#-]+){4}")


def next_time(cron: str, timezone: str, after: datetime) -> datetime:
    """Return the first time after `after` that a schedule names.

    Args:
        cron: Five fields: minute, hour, day of the month, month, day of the week.
        timezone: The IANA zone the schedule is read in, already checked.
        after: Any time with a zone.

    Returns:
        The time, in UTC.

    Raises:
        ValueError: If `cron` isn't a schedule, or never comes round.
    """
    if not _CRON_RE.fullmatch(cron):
        raise ValueError("This isn't a schedule Fumbo can follow.")
    try:
        found = croniter(cron, after.astimezone(ZoneInfo(timezone))).get_next(datetime)
    except CroniterError as e:
        raise ValueError("This schedule never comes round.") from e
    return found.astimezone(UTC)


def check_timezone(name: str) -> str:
    """Return a time zone's name if it is a real one.

    Raises:
        ValueError: If there's no such zone.
    """
    if name not in available_timezones():
        raise ValueError("This isn't a time zone, such as Africa/Nairobi.")
    return name
