# Редактирование и повторная подача бронирований.
"""Edit booking requests and process resubmissions without losing confirmed data."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID


from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user
from ..utils.choices import Status
from ..utils.notifications import send_booking_emails
from ..utils.variables import (
    BOOKING_INFORMATION_FIELDS,
    EDITABLE_BOOKING_FIELDS,
)
from .dates import validate_confirmed_change_deadline
from .exceptions import PriceConfirmationRequired
from .state import lock_booking
from .workflow import save_booking_result, save_inactive_booking

if TYPE_CHECKING:
    from apps.bookings.models import Booking
    from apps.users.models import User


def update_booking(
    *,
    user: User,
    booking_id: UUID | str,
    changes: Mapping[str, date | str | int | bool],
    accepted_total_price: Decimal | None = None,
) -> Booking:
    # Изменить заявку; при отказе сохранить прежнюю подтверждённую бронь.
    """Edit an owned request and process any submission or resubmission.

    Lock the active user, listing, and booking before applying changes. A failed
    edit leaves an existing confirmed booking unchanged; validation refusals
    also notify its tenant. Price-consent requests do not send a refusal email.

    Args:
        user: The tenant requesting the edit.
        booking_id: The request to update.
        changes: Submitted editable fields and an optional draft or pending status.
        accepted_total_price: The exact proposed price accepted by the tenant.

    Returns:
        The current booking after applying and processing the changes.

    Raises:
        PermissionDenied: The user is unavailable or is not the booking's tenant.
        ValidationError: The request cannot be edited or its new data is invalid.
        PriceConfirmationRequired: A changed confirmed total requires consent.
        Booking.DoesNotExist: The booking or its expected listing link is absent.
    """
    was_confirmed = False
    changes = dict(changes)

    try:
        with transaction.atomic():
            user = lock_active_user(user=user)
            listing, booking = lock_booking(booking_id)

            if booking.user_id != user.pk:
                raise PermissionDenied(_("You can only edit your own bookings."))
            if booking.deleted_at is not None:
                raise ValidationError(_("A deleted booking cannot be edited."))

            if booking.status == Status.COMPLETED:
                raise ValidationError(_("Completed bookings cannot be edited."))

            was_confirmed = booking.status == Status.CONFIRMED
            requested_status = changes.pop("status", None)
            if requested_status not in (None, Status.DRAFT, Status.PENDING):
                raise ValidationError({
                    "status": _("Only draft or pending can be requested."),
                })
            if set(changes) - set(EDITABLE_BOOKING_FIELDS):
                raise ValidationError(_("Invalid fields were provided for updating."))
            # Проверка по прежним датам до применения изменений.
            validate_confirmed_change_deadline(listing, booking)

            changed_fields = {
                field
                for field, value in changes.items()
                if getattr(booking, field) != value
            }

            status_requested = (
                requested_status is not None
                and requested_status != booking.status
            )

            if not changed_fields and not status_requested:
                return booking

            for field in changed_fields:
                setattr(booking, field, changes[field])

            # Комментарий и контакты не изменяют подтверждённые условия.
            if (
                was_confirmed
                and not status_requested
                and changed_fields.issubset(BOOKING_INFORMATION_FIELDS)
            ):
                booking.full_clean()
                booking._notify_booking_update = True
                booking.save(
                    update_fields=[*sorted(changed_fields), "updated_at"],
                )
                return booking

            if requested_status == Status.DRAFT:
                booking.status = Status.DRAFT
                booking.decision_reason = ""
                booking.decided_at = None
                booking.review_deadline = None

            if (
                booking.status in (Status.DRAFT, Status.CANCELLED)
                and requested_status != Status.PENDING
            ):
                return save_inactive_booking(booking)

            # Фактическое изменение просроченной заявки запускает новое рассмотрение.
            if booking.status == Status.PENDING and (
                booking.review_deadline is None
                or booking.review_deadline <= timezone.now()
            ):
                booking.review_deadline = None

            booking._notify_booking_update = True
            return save_booking_result(
                listing, booking, keep_confirmed=was_confirmed,
                accepted_total_price=accepted_total_price,
            )

    except PriceConfirmationRequired:
        # Запрос согласия не является отказом и не требует письма.
        raise

    except ValidationError as error:
        # В текущей конфигурации без ATOMIC_REQUESTS транзакция уже откатилась.
        if was_confirmed:
            send_booking_emails(
                booking_id=booking_id,
                subject="Booking modification declined",
                body=(
                    f"Booking: {booking_id}\n"
                    "Your booking remains unchanged.\n"
                    + "\n".join(error.messages)
                ),
                recipients=(user.email,),
            )
        raise
