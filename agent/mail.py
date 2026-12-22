"""Sending email over SMTP (architecture §2.9)."""

import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from config import Settings

SMTP_TIMEOUT_SECONDS = 30  # a stuck mail server mustn't hold a worker


@dataclass(frozen=True)
class Email:
    """A plain-text email to one recipient."""

    to: str
    subject: str
    body: str


class Mailer(Protocol):
    """Sends email."""

    def send(self, email: Email) -> None:
        """Send `email`, raising `OSError` (which includes SMTP errors) if it can't."""


class SmtpMailer:
    """Send email through the SMTP server in the settings.

    STARTTLS is used whenever the server offers it, and the login only when a user
    name is set, so the same code works with Mailpit and with a real provider.
    """

    def __init__(self, settings: Settings) -> None:
        """Read the server, login and sender address from the settings."""
        self._settings = settings

    def send(self, email: Email) -> None:
        """Send `email` over one SMTP connection.

        Raises:
            smtplib.SMTPException: If the server refuses the login or the message.
            OSError: If the server can't be reached.
        """
        settings = self._settings
        message = EmailMessage()
        message["From"] = settings.email_from
        message["To"] = email.to
        message["Subject"] = " ".join(email.subject.split())  # a header is one line
        message.set_content(email.body)
        with smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS
        ) as smtp:
            smtp.ehlo()
            if smtp.has_extn("starttls"):
                smtp.starttls()
                smtp.ehlo()
            if settings.smtp_username is not None:
                password = settings.smtp_password
                smtp.login(settings.smtp_username, password.get_secret_value() if password else "")
            smtp.send_message(message)
