# Уведомления о создании заявки и изменении её статуса.
"""Schedule booking status notifications only after a successful transaction."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import logging
from functools import partial

from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Booking
from .utils.choices import Status
from .utils.notifications import send_booking_emails

logger = logging.getLogger(__name__)

@receiver(pre_save, sender=Booking, dispatch_uid="bookings.remember_status_for_email",)
def remember_status(
    sender: type[Booking], instance: Booking, using: str, raw: bool = False,
    update_fields: Iterable[str] | None = None, **kwargs: Any,
) -> None:
    # Определить, изменяется ли статус перед сохранением.
    """Remember whether an existing booking's status is about to change."""
    instance._email_status_changed = False
    if raw or instance._state.adding:
        return
    if update_fields is not None and "status" not in update_fields:
        return

    previous_status = (sender.all_objects.using(using).filter(pk=instance.pk)
                       .values_list("status", flat=True).first())

    instance._email_status_changed = (previous_status != instance.status)


@receiver(post_save, sender=Booking, dispatch_uid="bookings.send_status_email",)
def schedule_status_email(
    sender: type[Booking], instance: Booking, created: bool, using: str,
    raw: bool = False, **kwargs: Any,
) -> None:
    # Отправить уведомления после успешной фиксации транзакции.
    """Schedule the booking event log and eligible emails after the transaction commits."""
    if raw:
        return

    status_changed = getattr(instance, "_email_status_changed", False)
    edited = instance.__dict__.pop("_notify_booking_update", False)
    if not created and not status_changed and not edited:
        return

    event = (
        "created"
        if created
        else "updated"
        if edited
        else "status_changed"
    )

    transaction.on_commit(
        partial(
            logger.info,
            "Booking event=%s booking_id=%s user_id=%s status=%s reason=%s",
            event,
            instance.pk,
            instance.user_id,
            instance.status,
            instance.decision_reason,
        ),
        using=using,
        robust=True,
    )

    if instance.status not in (
        Status.PENDING,
        Status.CONFIRMED,
        Status.REJECTED,
        Status.CANCELLED,
    ):
        return

    booking = (sender.all_objects.using(using)
               .select_related("user", "listing__user")
               .get(pk=instance.pk))

    event = "Booking updated" if edited else "Booking"
    subject = f"{event} — {booking.get_status_display()}"

    body =  (
        f"Booking: {booking.pk}\n"
        f"Listing: {booking.listing.title}\n"
        f"Check-in: {booking.start_date}\n"
        f"Check-out: {booking.end_date}\n"
        f"Guests: {booking.guests_count}\n"
        f"With pets: {'yes' if booking.has_pets else 'no'}\n"
        f"Total price: {booking.total_price}\n"
        f"Status: {booking.get_status_display()}\n"
    )

    if booking.decision_reason:
        body += (
            f"Decision reason: "
            f"{booking.get_decision_reason_display()}\n"
        )

    if booking.status == Status.PENDING and booking.review_deadline is not None:
        deadline = timezone.localtime(booking.review_deadline,)
        body += (f"Review deadline: {deadline:%d.%m.%Y %H:%M %Z}\n"
                    "Dates are not reserved during the review period.\n")
    if booking.description:
        body += f"Renter comment: {booking.description}\n"

    recipients = tuple(sorted({booking.user.email, booking.listing.user.email,}))

    callback = partial(send_booking_emails, booking_id=booking.pk, # partial() подготавливает вызов функции с конкретными данными письма.
                       subject=subject, body=body, recipients=recipients) # Данные фиксируются в момент события,
                                                                        # поэтому последующие изменения объекта не изменят уже подготовленное сообщение.
    transaction.on_commit(callback, using=using, robust=True)