"""Редактирование и повторная подача бронирований."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user
from ..utils.choices import Status
from ..utils.notifications import send_booking_emails
from ..utils.variables import EDITABLE_BOOKING_FIELDS
from .dates import validate_confirmed_change_deadline
from .state import lock_booking
from .workflow import save_booking_result, save_inactive_booking


def update_booking(*, user, booking_id, changes):
    """Изменить заявку; при отказе сохранить прежнюю подтверждённую бронь."""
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

            changed = any(
                getattr(booking, field) != value
                for field, value in changes.items()
            )
            status_requested = (
                requested_status is not None
                and requested_status != booking.status
            )
            if not changed and not status_requested:
                return booking

            for field, value in changes.items():
                setattr(booking, field, value)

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
            )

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
