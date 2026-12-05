# Блокировки и сохранение результатов решений по заявкам.
"""Lock booking records consistently and save decision results."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from apps.bookings.models import Booking
from apps.listings.models import Listing

from ..utils.choices import DecisionReason, Status


def set_decision(
    booking: Booking, *, status: str, reason: str, now: datetime,
) -> Booking:
    # Сохранить решение и вызвать сигнал уведомления.
    """Save the booking status, decision reason, and decision time."""
    # set_decision() одинаково сохраняет результат и время.
    booking.status = status
    booking.decision_reason = reason
    booking.decided_at = now

    booking.save(update_fields=['status', 'decision_reason', 'decided_at', 'updated_at'])

    return booking


def reject_overlapping_requests(booking: Booking, *, now: datetime) -> None:
    # Отклонить ожидающие заявки на даты подтверждённой брони.
    """Reject pending requests that overlap a newly confirmed booking.

    Call inside the transaction holding the listing and confirmed-booking locks.
    Requests whose review deadline has passed receive the timeout reason;
    other overlapping pending requests receive the dates-unavailable reason.
    """
    # reject_overlapping_requests() освобождает систему
    # от конфликтующих ожидающих заявок после подтверждения.
    waiting = (Booking.all_objects.select_for_update()
               .filter(listing_id=booking.listing_id,
                        status=Status.PENDING,
                        start_date__lt=booking.end_date,
                        end_date__gt=booking.start_date,)
               .exclude(pk=booking.pk).order_by("pk"))

    for other in waiting:
        reason = DecisionReason.DATES_UNAVAILABLE

        if (
                other.review_deadline is not None
                and other.review_deadline <= now
        ):
            reason = DecisionReason.REVIEW_TIMEOUT

        set_decision(
            other,
            status=Status.REJECTED,
            reason=reason,
            now=now,
        )


def lock_booking(
    booking_id: UUID | str,
    listing_id: UUID | None = None,
) -> tuple[Listing, Booking]:
    # Заблокировать объявление, затем бронь в едином порядке.
    """Lock the listing first and then return its locked booking.

    Call inside a transaction. The consistent listing-then-booking order avoids
    introducing a different lock order between booking operations.

    Args:
        booking_id: The booking UUID or its string representation.
        listing_id: Optional UUID of the listing the booking must belong to.

    Returns:
        A pair containing the locked listing and locked booking.

    Raises:
        Booking.DoesNotExist: The booking or the expected listing link is absent.
        Listing.DoesNotExist: The related listing no longer exists.
    """
    # lock_booking() обеспечивает единый порядок блокировок.
    reference = Booking.all_objects.only("listing_id").get(pk=booking_id)

    if (listing_id is not None
            and reference.listing_id != listing_id):
        raise Booking.DoesNotExist()

    listing = Listing.all_objects.select_for_update().get(pk=reference.listing_id)

    booking = Booking.all_objects.select_for_update().get(pk=booking_id, listing_id=listing.pk,)

    return listing, booking




