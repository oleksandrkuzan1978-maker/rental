# Проверка доступности объявления и условий проживания.
"""Evaluate listing availability and reasons to reject a stay."""

from __future__ import annotations

from typing import TYPE_CHECKING


from apps.bookings.models import Booking
from apps.listings.utils.choices import ListingStatus

from ..utils.choices import DecisionReason, Status
from apps.users.models import User

if TYPE_CHECKING:
    from apps.listings.models import Listing

def listing_is_available(listing: Listing) -> bool:
    # Проверить объявление и активность его владельца.
    """Check that a listing is published, configured, and owned by an active user."""
    return (
        listing.status == ListingStatus.PUBLISHED
        and listing.deleted_at is None
        and listing.price_per_night is not None
        and listing.max_guests is not None
        and User.objects.filter(
            pk=listing.user_id,
            is_active=True,
        ).exists()
    )


def rejection_reason(listing: Listing, booking: Booking) -> str:
    # Найти причину отказа под блокировкой объявления.
    """Return the first listing or stay rejection reason.

    Call while the listing is locked inside the current transaction.

    Returns:
        A rejection-reason code, or an empty string when no rule blocks the stay.
    """
    # rejection_reason() возвращает код причины либо пустую строку, если препятствий нет.
    if not listing_is_available(listing):
        return DecisionReason.LISTING_UNAVAILABLE

    return stay_rejection_reason(listing, booking)


def stay_rejection_reason(listing: Listing, booking: Booking) -> str:
    # Проверить условия проживания у уже проверенного доступного объявления.
    #
    # Вызывать внутри транзакции после блокировки объявления.
    """Check capacity, pets, and overlaps for an already available listing.

    Call inside a transaction after locking the listing and checking its
    availability. Only confirmed bookings occupy dates; this request is excluded
    from its own overlap check.

    Returns:
        A rejection-reason code, or an empty string when the stay is allowed.
    """
    if booking.guests_count > listing.max_guests:
        return DecisionReason.CAPACITY_EXCEEDED

    if booking.has_pets and not listing.pets_allowed:
        return DecisionReason.PETS_NOT_ALLOWED

    # Только подтверждённая бронь занимает даты.
    occupied = Booking.all_objects.select_for_update().filter(
        listing_id=listing.pk,
        status=Status.CONFIRMED,
        start_date__lt=booking.end_date,
        end_date__gt=booking.start_date,
    ).exclude(pk=booking.pk).exists()

    if occupied:
        return DecisionReason.DATES_UNAVAILABLE
    return ""


