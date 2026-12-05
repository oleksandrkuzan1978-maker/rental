"""Создание заявки с автоматическим определением результата."""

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
    """Создать заявку и определить результат до первого сохранения."""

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