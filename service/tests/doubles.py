"""Stand-ins for what the service doesn't own."""

from kombu.exceptions import OperationalError


class RecordingSender:
    """Records the Celery tasks the service would send."""

    def __init__(self) -> None:
        """Start with nothing sent."""
        self.sent: list[tuple[str, tuple[str, ...]]] = []

    def send(self, name: str, *args: str) -> None:
        """Record a task by its name and arguments."""
        self.sent.append((name, args))


class BrokenSender:
    """A broker that can't be reached."""

    def send(self, name: str, *args: str) -> None:
        """Fail as Celery does when Redis is down."""
        raise OperationalError("The broker can't be reached.")
