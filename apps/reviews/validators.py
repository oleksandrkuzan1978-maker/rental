# Общие проверки правил работы с отзывами.
"""Validate the time window for creating, editing, and restoring reviews."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .variables import REVIEW_CREATION_PERIOD

if TYPE_CHECKING:
    from apps.bookings.models import Booking


def validate_review_period(booking: Booking) -> None:
    # Проверить срок создания, изменения или восстановления отзыва.
    """Require a recorded completion time and an unexpired review period."""
    if booking.decided_at is None:
        raise ValidationError(
            _("The booking completion time is not recorded.")
        )

    if timezone.now() > booking.decided_at + REVIEW_CREATION_PERIOD:
        raise ValidationError(
            _("The period for creating, editing or restoring a review has expired.")
        )
