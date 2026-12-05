# Общая проверка и сохранение результата подачи заявки.
"""Validate submitted requests and save rejection, review, or confirmation results."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING


from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from django.utils import timezone

from ..utils.choices import DecisionReason, Status
from .dates import validate_dates
from .rules import listing_is_available, stay_rejection_reason
from .state import reject_overlapping_requests
from .exceptions import PriceConfirmationRequired

if TYPE_CHECKING:
    from apps.bookings.models import Booking
    from apps.listings.models import Listing

def save_inactive_booking(booking: Booking) -> Booking:
    # Сохранить черновик или отменённую заявку без повторной подачи.
    """Validate and save a draft or cancelled request without submitting it."""
    if booking.total_price is None:
        booking.total_price = 0

    booking.full_clean()
    booking.save()
    return booking


def save_booking_result(
    listing: Listing,
    booking: Booking,
    *,
    keep_confirmed: bool = False,
    accepted_total_price: Decimal | None = None,
) -> Booking:
    # Вызвать внутри транзакции после блокировки объявления.
    """Validate a submitted request and save its processing result.

    Call only inside a transaction after locking the listing and any existing
    booking. Keep a pending request's existing review deadline when present.

    Args:
        listing: The locked listing whose current conditions apply.
        booking: The new or edited request to process.
        keep_confirmed: Preserve confirmation when valid edits need no owner review.
        accepted_total_price: The exact recalculated price accepted by the tenant.

    Returns:
        The request saved as rejected, pending, or confirmed.

    Raises:
        ValidationError: Request data is invalid, the listing is unavailable, or
            edits to a confirmed booking fail its stay rules.
        PriceConfirmationRequired: A confirmed booking's new total needs consent.
    """
    validate_dates(booking.start_date, booking.end_date)

    if (
        booking.requires_owner_approval
        and not booking.description.strip()
    ):
        raise ValidationError({
            "description": _("Describe the special conditions that require approval."),
        })

    if not listing_is_available(listing):
        raise ValidationError({
            "listing": _("The listing is unavailable or has not been configured."),
        })

    previous_total_price = booking.total_price
    booking.total_price = (
        listing.price_per_night
        * (booking.end_date - booking.start_date).days
    )

    booking.full_clean()

    reason = stay_rejection_reason(listing, booking)

    if keep_confirmed and reason:
        raise ValidationError({"non_field_errors": DecisionReason(reason).label,})

    # Согласие должно относиться к сумме, рассчитанной под блокировками.
    if (
        keep_confirmed
        and booking.total_price != previous_total_price
        and accepted_total_price != booking.total_price
    ):
        raise PriceConfirmationRequired(
            current_total_price=previous_total_price,
            proposed_total_price=booking.total_price,
        )

    now = timezone.now()

    # сохранение прежнего дедлайна
    previous_deadline = (
        booking.review_deadline
        if booking.status == Status.PENDING
        else None
    )
    booking.decision_reason = reason
    booking.decided_at = None
    booking.review_deadline = None

    if reason:
        booking.status = Status.REJECTED
        booking.decided_at = now

    elif booking.requires_owner_approval or (not keep_confirmed and not listing.instant_booking_enabled):
        booking.status = Status.PENDING
        booking.review_deadline = (
            previous_deadline or now + listing.owner_review_time
        )

    else:
        booking.status = Status.CONFIRMED
        booking.decision_reason = DecisionReason.AUTO_CONFIRMED
        booking.decided_at = now

    booking.save()

    if booking.status == Status.CONFIRMED:
        reject_overlapping_requests(booking, now=now)

    return booking
