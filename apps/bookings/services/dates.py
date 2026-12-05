# Проверка дат бронирования.
"""Validate booking dates and the deadline for changing confirmed bookings."""

from __future__ import annotations

from typing import TYPE_CHECKING


from datetime import date, datetime, timedelta

from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from django.utils import timezone

from ..utils.variables import (
    MAX_ADVANCE_BOOKING_MONTHS,
    MAX_STAY_MONTHS,
    CANCELLATION_NOTICE,
)
from ..utils.choices import Status

if TYPE_CHECKING:
    from apps.bookings.models import Booking
    from apps.listings.models import Listing


def _add_months(day: date, months: int) -> date:
    # Прибавить календарные месяцы с учётом последнего дня месяца.
    """Add calendar months, clamping the day to the last valid day of the target month."""
    year, month_index = divmod(
        day.year * 12 + day.month - 1 + months,
        12,
    )
    month = month_index + 1

    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)

    last_day = (next_month - timedelta(days=1)).day

    return day.replace(
        year=year,
        month=month,
        day=min(day.day, last_day),
    )


def validate_dates(start_date: date, end_date: date) -> None:
    # Проверить даты новой заявки по ограничениям проекта.
    """Check arrival, departure, advance-booking, and maximum-stay limits."""
    today = timezone.localdate()

    if start_date < today:
        raise ValidationError(_("The arrival date cannot be in the past."))

    if start_date > _add_months(today, MAX_ADVANCE_BOOKING_MONTHS):
        raise ValidationError(_("Move-in is possible no later than %(months)s months from now."
                                ) % {"months": MAX_ADVANCE_BOOKING_MONTHS})

    if end_date <= start_date:
        raise ValidationError(_("The departure date must be later than the arrival date."))

    if end_date > _add_months(start_date, MAX_STAY_MONTHS):
        raise ValidationError(_(
            "The duration of the stay cannot exceed "
            "%(months)s months.") % {"months": MAX_STAY_MONTHS})


def cancellation_deadline(listing: Listing, booking: Booking) -> datetime:
    """Return the cancellation cutoff using the project's current notice rule."""
    check_in = timezone.make_aware(
        datetime.combine(booking.start_date, listing.check_in_time),
        timezone.get_default_timezone(),
    )
    return check_in - CANCELLATION_NOTICE


def validate_confirmed_change_deadline(
    listing: Listing,
    booking: Booking,
    *,
    now: datetime | None = None,
) -> None:
    # Проверить срок изменения, отмены и удаления подтверждённой брони.
    """Reject changes to a confirmed booking at or after its cancellation deadline."""
    if booking.status != Status.CONFIRMED:
        return

    if (now or timezone.now()) >= cancellation_deadline(listing, booking):
        raise ValidationError(_(
            "This confirmed booking can no longer be modified, cancelled or deleted."
        ))
