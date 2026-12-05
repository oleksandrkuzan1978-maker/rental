# Отправка уведомлений участникам бронирования.
"""Send booking emails without letting delivery failures interrupt business operations."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from uuid import UUID

from django.core.mail import send_mail
from django.utils.translation import gettext_lazy as _


logger = logging.getLogger(__name__)


def send_booking_emails(
    *,
    booking_id: UUID | str,
    subject: str,
    body: str,
    recipients: Iterable[str],
) -> None:
    # Попытаться отправить письмо каждому участнику бронирования.
    """Send the booking message separately to each recipient.

    Log delivery errors and continue with the remaining recipients instead of
    letting email failures interrupt the booking operation.

    Args:
        booking_id: The booking identifier included in log messages.
        subject: The email subject.
        body: The plain-text email message.
        recipients: The email addresses to notify.
    """

    for recipient in recipients:

        try:
            sent = send_mail(
                subject=subject,
                message=body,
                from_email=None,
                recipient_list=[recipient],
                fail_silently=False,
            )

            if sent != 1:
                raise RuntimeError(
                    _("The mail server did not accept the message.")
                )

        except Exception:
            logger.exception(
                "Failed to send notification: booking_id=%s",
                booking_id,
            )

        else:
            logger.info(
                "Notification sent: booking_id=%s",
                booking_id,
            )
