# Отмена бронирования арендатором или владельцем объявления.
"""Cancel bookings using tenant and listing-owner cancellation rules."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID


from datetime import datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user

from ..utils.choices import DecisionReason, Status
from .dates import validate_confirmed_change_deadline
from .state import lock_booking

if TYPE_CHECKING:
    from apps.bookings.models import Booking
    from apps.users.models import User


@transaction.atomic
def cancel_booking(*, user: User, booking_id: UUID | str) -> Booking:
    # Отменить бронь с учётом роли пользователя и срока отмены.
    """Cancel a booking after checking the actor's role and applicable deadline."""
    user = lock_active_user(user=user)
    listing, booking = lock_booking(booking_id)

    is_tenant = booking.user_id == user.pk
    is_owner = listing.user_id == user.pk

    if not (is_tenant or is_owner):
        raise PermissionDenied(
            _("Only the tenant or listing owner can cancel this booking.")
        )

    if booking.deleted_at is not None:
        raise ValidationError(
            _("A deleted booking cannot be cancelled.")
        )

    # Повторная отмена не меняет причину и время первого решения.
    if booking.status == Status.CANCELLED:
        return booking

    now = timezone.now()

    if is_tenant:
        if booking.status not in (Status.PENDING, Status.CONFIRMED):
            raise ValidationError(
                _("Only pending or confirmed bookings can be cancelled.")
            )
        validate_confirmed_change_deadline(listing, booking, now=now)
        reason = DecisionReason.USER_CANCELLED
    else:
        if booking.status != Status.CONFIRMED:
            raise ValidationError(
                _("The listing owner can only cancel confirmed bookings.")
            )
        check_in = timezone.make_aware(
            datetime.combine(booking.start_date, listing.check_in_time),
            timezone.get_default_timezone(),
        )
        if now >= check_in:
            raise ValidationError(
                _("The booking cannot be cancelled after check-in has started.")
            )
        reason = DecisionReason.OWNER_CANCELLED

    booking.status = Status.CANCELLED
    booking.decision_reason = reason
    booking.decided_at = now
    booking.review_deadline = None

    booking.save(update_fields=[
        "status",
        "decision_reason",
        "decided_at",
        "review_deadline",
        "updated_at",
    ])

    return booking
