"""Test doubles for what the agent doesn't own: the Redis channel, the broker and email."""

import smtplib
from dataclasses import dataclass, field

from mail import Email


@dataclass
class RecordingPublisher:
    """Keep every message the code publishes, in order, instead of sending it to Redis."""

    messages: list[tuple[str, str]] = field(default_factory=list)

    def publish(self, channel: str, message: str) -> None:
        """Record `message` as published on `channel`."""
        self.messages.append((channel, message))


@dataclass
class RecordingSender:
    """Keep every Celery task the code sends, in order, instead of sending it to the broker."""

    sent: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)

    def send(self, name: str, *args: str) -> None:
        """Record a task named `name` as sent with `args`."""
        self.sent.append((name, args))


@dataclass
class RecordingMailer:
    """Keep every email instead of sending it; set `fail` to make sending raise."""

    sent: list[Email] = field(default_factory=list)
    fail: bool = False

    def send(self, email: Email) -> None:
        """Record `email`, or raise an SMTP error if `fail` is set."""
        if self.fail:
            raise smtplib.SMTPServerDisconnected("The test mail server hung up.")
        self.sent.append(email)
