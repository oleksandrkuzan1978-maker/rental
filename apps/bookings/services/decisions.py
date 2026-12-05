"""Решение владельца и автоматический отказ по истечении срока."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID


from functools import partial

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from ..utils.choices import DecisionReason, Status
from .rules import rejection_reason
from .state import (
    lock_booking,
    reject_overlapping_requests,
    set_decision,
)
from apps.base.services.access import lock_active_user
from ..utils.notifications import send_booking_emails

if TYPE_CHECKING:
    from apps.bookings.models import Booking
    from apps.users.models import User

# Здесь собраны операции над уже созданной заявкой.
# Обработка дедлайна использует те же блокировки
# и способ сохранения решения, что и действие владельца.
@transaction.atomic
def decide_booking(
    *,
    user: User,
    booking_id: UUID | str,
    approve: bool,
    listing_id: UUID | None = None,
) -> Booking:
    """Применить решение владельца с проверкой срока и доступности."""

    user = lock_active_user(user=user)

    listing, booking = lock_booking(booking_id, listing_id)

    if listing.user_id != user.pk:
        raise PermissionDenied()

    if booking.deleted_at is not None:
        raise ValidationError(_("A deleted request cannot be considered."))

    expected_status = (
        Status.CONFIRMED if approve else Status.REJECTED
    )

    # Повторное нажатие той же кнопки возвращает существующий результат.
    if booking.status == expected_status:
        return booking

    if booking.status != Status.PENDING:
        raise ValidationError(
            _("The request has already been processed. Please update its status.")
        )

    now = timezone.now()

    if (
        booking.review_deadline is None
        or booking.review_deadline <= now
    ):
        return set_decision(
            booking,
            status=Status.REJECTED,
            reason=DecisionReason.REVIEW_TIMEOUT,
            now=now,
        )

    if not approve:
        return set_decision(
            booking,
            status=Status.REJECTED,
            reason=DecisionReason.OWNER_REJECTED,
            now=now,
        )

    # Правила объявления могли измениться за время ожидания.
    reason = rejection_reason(listing, booking)

    if booking.start_date < timezone.localdate():
        reason = DecisionReason.REVIEW_TIMEOUT

    if reason:
        return set_decision(
            booking,
            status=Status.REJECTED,
            reason=reason,
            now=now,
        )

    set_decision(
        booking,
        status=Status.CONFIRMED,
        reason=DecisionReason.OWNER_CONFIRMED,
        now=now,
    )

    reject_overlapping_requests(booking, now=now)
    return booking


def confirm_booking(
    *, user: User, listing_id: UUID, booking_id: UUID | str,
) -> Booking:
    """Подтвердить бронь от имени явно переданного владельца."""
    return decide_booking(
        user=user,
        listing_id=listing_id,
        booking_id=booking_id,
        approve=True,
    )


@transaction.atomic
def expire_booking(*, booking_id: UUID | str) -> Booking:
    """Отклонить просроченную заявку после проверки под блокировкой."""
    _, booking = lock_booking(booking_id)
    now = timezone.now()

    if (
        booking.status == Status.PENDING
        and booking.review_deadline is not None
        and booking.review_deadline <= now
    ):
        set_decision(
            booking,
            status=Status.REJECTED,
            reason=DecisionReason.REVIEW_TIMEOUT,
            now=now,
        )

    return booking

@transaction.atomic
def complete_booking(
    *, booking_id: UUID | str, user: User | None = None,
) -> Booking:
    """Завершить бронь автоматически по сроку или вручную владельцем.

    При переданном user проверить владельца и разрешить досрочное
    завершение. Без user завершать только после времени выезда.
    """
    if user is not None:
        user = lock_active_user(user=user)

    listing, booking = lock_booking(booking_id)

    if user is not None and listing.user_id != user.pk:
        raise PermissionDenied(
            _("Only the listing owner can complete this booking.")
        )

    if booking.deleted_at is not None:
        if user is not None:
            raise ValidationError(
                _("A deleted booking cannot be completed.")
            )
        return booking

    # Повторное завершение не меняет дату принятого решения.
    if booking.status == Status.COMPLETED:
        return booking

    if booking.status != Status.CONFIRMED:
        if user is not None:
            raise ValidationError(
                _("Only confirmed bookings can be completed.")
            )

        return booking

    now = timezone.now()

    now = timezone.now()
    local_now = timezone.localtime(
        now,
        timezone.get_default_timezone(),
    )

    current_moment = (local_now.date(), local_now.time())
    arrival = (booking.start_date, listing.check_in_time)
    departure = (booking.end_date, listing.check_out_time)

    if user is not None and current_moment < arrival:
        raise ValidationError(
            _("The booking cannot be completed before check-in.")
        )

    # Автоматическое завершение разрешено только после времени выезда.
    if user is None and current_moment < departure:
        return booking

    completed_early = (
        user is not None
        and current_moment < departure
    )

    booking.status = Status.COMPLETED
    booking.decided_at = now

    booking.save(update_fields=[
        "status",
        "decided_at",
        "updated_at",
    ])
    if completed_early:
        body = (
            f"Booking: {booking.pk}\n"
            f"Listing: {listing.title}\n"
            "The listing owner has completed your booking early.\n"
            f"Completed at: {local_now:%d.%m.%Y %H:%M %Z}\n"
            f"Scheduled check-out: "
            f"{booking.end_date:%d.%m.%Y} "
            f"{listing.check_out_time:%H:%M}\n"
            "Status: Completed\n"
        )

        transaction.on_commit(
            partial(
                send_booking_emails,
                booking_id=booking.pk,
                subject="Your booking was completed early",
                body=body,
                recipients=(booking.user.email,),
            ),
            using=booking._state.db,
            robust=True,
        )

    return booking

