"""Test doubles for what the agent doesn't own: the Redis channel, the broker and email."""

import smtplib
from dataclasses import dataclass, field

from mail import Email
from sources import SourceError
from sources.fetch import FetchedPage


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
    refuses: set[str] = field(default_factory=set)
    """Addresses the mail server doesn't accept."""

    def send(self, email: Email) -> None:
        """Record `email`, or raise an SMTP error if `fail` is set."""
        if self.fail:
            raise smtplib.SMTPServerDisconnected("The test mail server hung up.")
        if email.to in self.refuses:
            raise smtplib.SMTPRecipientsRefused({email.to: (550, b"No such user")})
        self.sent.append(email)


@dataclass
class FakeFetcher:
    """Serve pages from memory; any other address is unreachable."""

    pages: dict[str, FetchedPage] = field(default_factory=dict)

    def serve(self, url: str, content: str, mime_type: str = "text/csv") -> None:
        """Serve `content` at `url` from now on."""
        self.pages[url] = FetchedPage(url=url, content=content.encode(), mime_type=mime_type)

    def fetch(self, url: str) -> FetchedPage:
        """Return the page served at `url`."""
        if url not in self.pages:
            raise SourceError("The source page could not be reached.")
        return self.pages[url]
