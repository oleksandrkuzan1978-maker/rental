"""Describe booking actions using the same deadlines as service validation."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from apps.bookings.models import Booking
    from apps.users.models import User

from django.utils import timezone

from apps.bookings.utils.choices import Status
from apps.reviews.variables import REVIEW_CREATION_PERIOD
from .dates import cancellation_deadline


def available_booking_actions(booking: Booking, user: User | AnonymousUser | None) -> list[str]:
    """Return UI hints; every write operation still validates current database state."""
    if user is None or not user.is_authenticated or not user.is_active or user.deleted_at is not None:
        return []
    tenant = booking.user_id == user.pk
    owner = booking.listing.user_id == user.pk
    if not (tenant or owner):
        return []
    if booking.deleted_at is not None:
        return (["restore"] if tenant and not booking.restore_requires_superuser
                and booking.status in (Status.DRAFT, Status.REJECTED, Status.CANCELLED, Status.COMPLETED)
                else [])
    now = timezone.now()
    actions = []
    can_change = booking.status != Status.CONFIRMED or now < cancellation_deadline(booking.listing, booking)
    if tenant:
        if can_change:
            actions.append("delete")
            if booking.status != Status.COMPLETED:
                actions.append("edit")
        if booking.status in (Status.PENDING, Status.CONFIRMED) and can_change:
            actions.append("cancel")
        review = getattr(booking, "reviews", None)
        if (booking.status == Status.COMPLETED and review is None
                and booking.decided_at is not None
                and now <= booking.decided_at + REVIEW_CREATION_PERIOD):
            actions.append("create_review")
    if owner:
        if booking.status == Status.PENDING and booking.review_deadline is not None and now < booking.review_deadline:
            actions.extend(["approve", "reject"])
        if booking.status == Status.CONFIRMED:
            check_in = timezone.make_aware(
                datetime.combine(booking.start_date, booking.listing.check_in_time),
                timezone.get_default_timezone(),
            )
            if now < check_in and not tenant:
                actions.append("cancel")
            if now >= check_in:
                actions.append("complete")
    return actions
