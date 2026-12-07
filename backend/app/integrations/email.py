"""Email sender abstraction with Console (dev/test) and SMTP (production) backends."""
from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage as MimeEmailMessage
import logging
import re
import smtplib
from typing import Optional, Protocol

from app.core.config import get_settings

logger = logging.getLogger("httt01.email")

_TOKEN_RE = re.compile(r"(token=)[^&\s]+", re.IGNORECASE)


@dataclass(frozen=True)
class EmailPayload:
    to_email: str
    subject: str
    body_text: str
    body_html: Optional[str] = None


# In-memory capture buffer for ConsoleEmailSender (useful in automated tests).
SENT_EMAILS: list[EmailPayload] = []


def clear_sent_emails() -> None:
    SENT_EMAILS.clear()


class EmailSender(Protocol):
    def send(self, payload: EmailPayload) -> None: ...


class ConsoleEmailSender:
    """Dev/test sender that records messages in memory and logs a redacted summary."""

    def send(self, payload: EmailPayload) -> None:
        SENT_EMAILS.append(payload)
        redacted_body = _TOKEN_RE.sub(r"\1***", payload.body_text)
        preview = redacted_body.replace("\n", " ")[:120]
        logger.info(
            "[console-email] to=%s subject=%r preview=%r",
            payload.to_email,
            payload.subject,
            preview,
        )


class SmtpEmailSender:
    """Production SMTP email sender configured from Settings."""

    def send(self, payload: EmailPayload) -> None:
        s = get_settings()
        if not s.SMTP_HOST:
            raise RuntimeError("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        msg = MimeEmailMessage()
        msg["From"] = s.SMTP_FROM
        msg["To"] = payload.to_email
        msg["Subject"] = payload.subject
        msg.set_content(payload.body_text)
        if payload.body_html:
            msg.add_alternative(payload.body_html, subtype="html")

        with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=10) as client:
            if s.SMTP_STARTTLS:
                client.starttls()
            if s.SMTP_USER and s.SMTP_PASSWORD:
                client.login(s.SMTP_USER, s.SMTP_PASSWORD)
            client.send_message(msg)


def get_email_sender() -> EmailSender:
    backend = get_settings().EMAIL_BACKEND.strip().lower()
    if backend == "smtp":
        return SmtpEmailSender()
    return ConsoleEmailSender()
