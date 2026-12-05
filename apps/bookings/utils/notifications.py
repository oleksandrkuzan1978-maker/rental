"""Отправка уведомлений участникам бронирования."""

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
    """Попытаться отправить письмо каждому участнику бронирования."""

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
