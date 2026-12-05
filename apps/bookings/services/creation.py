# Создание заявки с автоматическим определением результата.
"""Create booking requests and choose their initial processing result."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING
from uuid import UUID


from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.bookings.models import Booking
from apps.listings.models import Listing
from apps.base.services.access import lock_active_user
from ..utils.choices import Status
from .workflow import save_booking_result, save_inactive_booking

if TYPE_CHECKING:
    from apps.users.models import User


@transaction.atomic
def create_booking(
    *,
    user: User,
    listing_id: UUID | str,
    status: str = Status.PENDING,
    start_date: date,
    end_date: date,
    description: str = "",
    adults: int = 1,
    children: int = 0,
    has_pets: bool = False,
    requires_owner_approval: bool = False,
    show_phone: bool = True,
    show_email: bool = True,
) -> Booking:
    # Создать заявку и определить результат до первого сохранения.
    """Create a draft or process a new booking request atomically.

    Lock the active user and listing before choosing the result. A pending
    request does not reserve dates; only a confirmed booking occupies them.

    Args:
        user: The tenant creating the request.
        listing_id: The listing to book.
        status: The requested initial state, either draft or pending.
        start_date: The arrival date.
        end_date: The departure date.
        description: Optional comments, required for special conditions.
        adults: The number of adults staying.
        children: The number of children staying.
        has_pets: Whether the guests bring pets.
        requires_owner_approval: Whether special conditions need manual approval.
        show_phone: Whether the tenant permits their phone number to be shown.
        show_email: Whether the tenant permits their email address to be shown.

    Returns:
        The saved draft, pending, confirmed, or rejected booking request.

    Raises:
        PermissionDenied: The user is not an available authenticated account.
        ValidationError: The status, listing, or request data is invalid.
    """

    if status not in (Status.DRAFT, Status.PENDING):
        raise ValidationError({"status": _("Only draft or pending can be requested.")})

    user = lock_active_user(user=user)

    try:
        listing = Listing.objects.select_for_update().get(
            pk=listing_id,
        )
    except Listing.DoesNotExist:
        raise ValidationError({
            "listing": _("The listing is unavailable."),
        }) from None

    booking = Booking(
        user=user,
        listing=listing,
        status=status,
        start_date=start_date,
        end_date=end_date,
        description=description,
        adults=adults,
        children=children,
        has_pets=has_pets,
        requires_owner_approval=requires_owner_approval,
        show_phone=show_phone,
        show_email=show_email,
    )

    if status == Status.DRAFT:
        return save_inactive_booking(booking)

    return save_booking_result(listing, booking)