"""Отмена бронирования арендатором."""

from datetime import datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user

from ..utils.choices import DecisionReason, Status
from ..utils.variables import CANCELLATION_NOTICE
from .state import lock_booking


@transaction.atomic
def cancel_booking(*, user, booking_id):
    """Отменить собственную бронь с проверкой статуса и срока отмены."""
    user = lock_active_user(user=user)
    listing, booking = lock_booking(booking_id)

    if booking.user_id != user.pk:
        raise PermissionDenied(
            _("You can only cancel your own booking.")
        )

    if booking.deleted_at is not None:
        raise ValidationError(
            _("A deleted booking cannot be cancelled.")
        )

    # Повторная отмена не меняет причину и время первого решения.
    if booking.status == Status.CANCELLED:
        return booking

    if booking.status not in (Status.PENDING, Status.CONFIRMED):
        raise ValidationError(
            _("Only pending or confirmed bookings can be cancelled.")
        )

    now = timezone.now()

    if booking.status == Status.CONFIRMED:
        check_in = timezone.make_aware(
            datetime.combine(
                booking.start_date,
                listing.check_in_time,
            ),
            timezone.get_default_timezone(),
        )
        cancellation_deadline = check_in - CANCELLATION_NOTICE

        if now >= cancellation_deadline:
            raise ValidationError(
                _("The cancellation deadline has passed.")
            )

    booking.status = Status.CANCELLED
    booking.decision_reason = DecisionReason.USER_CANCELLED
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