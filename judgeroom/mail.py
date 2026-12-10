"""Sending notification email without letting a mail outage break a page."""

from __future__ import annotations

import logging
import smtplib

from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def notify(subject: str, body: str, to: list[str]) -> bool:
    """Send a plain-text email. Returns False (and logs) instead of raising on failure."""
    try:
        send_mail(subject, body, None, to)
    except (smtplib.SMTPException, OSError):
        logger.exception("Could not send email %r to %s", subject, ", ".join(to))
        return False
    return True
