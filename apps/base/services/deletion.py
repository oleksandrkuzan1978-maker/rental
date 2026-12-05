# Проверки прав и бизнес-правил удаления объектов проекта.
"""Apply ownership checks and business rules before soft deletion."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING


from django.utils.translation import gettext_lazy as _
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.utils.choices import DecisionReason, Status
from apps.listings.models import Listing, ListingFile
from apps.listings.utils.choices import ListingStatus
from apps.reviews.models import Review
from apps.users.models import User

from .access import lock_active_user

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from apps.base.models import SoftDeleteModel



def _mark_deleted(
    obj: SoftDeleteModel, *, now: datetime, actor: User,
) -> None:
    # Записать дату удаления после выполнения бизнес-проверок.
    """Mark a record as deleted and hide its dependent public content."""
    if obj.deleted_at is not None:
        return

    obj.deleted_at = now
    obj.restore_requires_superuser = actor.is_superuser
    fields = ["deleted_at", "restore_requires_superuser", "updated_at"]

    if isinstance(obj, User):
        obj.is_active = False
        fields.append("is_active")

    elif isinstance(obj, Listing):
        obj.status = ListingStatus.PAUSED
        fields.append("status")

    obj.save(update_fields=fields)

    if isinstance(obj, Listing):
        ListingFile.objects.filter(listing=obj).update(
            deleted_at=now,
            restore_requires_superuser=actor.is_superuser,
            updated_at=now,
        )
        Review.objects.filter(
            booking__listing_id=obj.pk,
        ).update(
            deleted_at=now,
            restore_requires_superuser=actor.is_superuser,
            updated_at=now,
        )


def _cancel_booking(
    booking: Booking, *, reason: str, now: datetime,
) -> None:
    # Отменить ожидающую или подтверждённую бронь перед удалением.
    """Cancel a pending or confirmed booking before hiding its record."""
    if booking.status not in (Status.PENDING, Status.CONFIRMED):
        return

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

def _delete_account(user: User, *, now: datetime, actor: User) -> None:
    # Удалить аккаунт и собственные записи при отсутствии CONFIRMED.
    """Hide an account and its records unless a confirmed booking prevents deletion."""
    owned_ids = set(
        Listing.all_objects.filter(user_id=user.pk)
        .values_list("pk", flat=True)
    )

    tenant_listing_ids = set(
        Booking.all_objects.filter(user_id=user.pk)
        .values_list("listing_id", flat=True)
    )

    # Сначала блокируем объявления в едином порядке.
    listings = list(
        Listing.all_objects.select_for_update()
        .filter(pk__in=owned_ids | tenant_listing_ids)
        .order_by("pk")
    )

    # Затем блокируем собственные брони и брони своих объявлений.
    bookings = list(
        Booking.all_objects.select_for_update()
        .filter(
            Q(user_id=user.pk)
            | Q(listing_id__in=owned_ids)
        )
        .order_by("pk")
    )

    if any(booking.status == Status.CONFIRMED for booking in bookings):
        raise ValidationError(
            _(
                "You cannot delete your account: you or your "
                "listings have confirmed bookings."
            )
        )

    for booking in bookings:
        _cancel_booking(
            booking,
            reason=DecisionReason.ACCOUNT_DELETED,
            now=now,
        )

        # Чужие заявки сохраняем в истории их арендаторов.
        if booking.user_id == user.pk:
            _mark_deleted(booking, now=now, actor=actor)

    for listing in listings:
        if listing.user_id == user.pk:
            _mark_deleted(listing, now=now, actor=actor)

    _mark_deleted(user, now=now, actor=actor)


@transaction.atomic
def soft_delete_object(
    *, obj: SoftDeleteModel, actor: User | AnonymousUser | None,
) -> tuple[int, dict[str, int]]:
    # Мягко Удалить собственный объект с проверкой прав и обязательств.
    """Soft-delete a record after checking ownership and business rules.

    Run the operation atomically. Confirmed bookings can prevent account or
    listing deletion, and confirmed booking deletion obeys its change deadline.

    Args:
        obj: The account, listing, attachment, booking, or review to hide.
        actor: The user requesting the operation.

    Returns:
        The number of root records deleted and counts keyed by model label.
        Repeating deletion of an already deleted record returns zero.

    Raises:
        PermissionDenied: The actor is unavailable or cannot delete the record.
        ValidationError: A related booking or another business rule blocks deletion.
        TypeError: The model does not support this deletion operation.
    """
    actor = lock_active_user(user=actor)

    if isinstance(obj, User):
        if obj.pk != actor.pk and not actor.is_superuser:
            raise PermissionDenied(_("You can only delete your own account."))

        if obj.pk == actor.pk:
            user = actor
        else:
            user = User.all_objects.select_for_update().get(pk=obj.pk)

        if user.deleted_at is not None:
            return 0, {}

        _delete_account(user, now=timezone.now(), actor=actor)

    elif isinstance(obj, Listing):
        listing = Listing.all_objects.select_for_update().get(pk=obj.pk)

        if listing.user_id != actor.pk and not actor.is_superuser:
            raise PermissionDenied(_("This listing belongs to another user."))

        if listing.deleted_at is not None:
            return 0, {}

        if Booking.all_objects.filter(
            listing_id=listing.pk,
            status=Status.CONFIRMED,
        ).exists():
            raise ValidationError(
                _("You cannot delete a listing with confirmed bookings.")
            )

        now = timezone.now()

        waiting = (
            Booking.all_objects.select_for_update()
            .filter(listing_id=listing.pk, status=Status.PENDING)
            .order_by("pk")
        )

        for booking in waiting:
            _cancel_booking(
                booking,
                reason=DecisionReason.LISTING_UNAVAILABLE,
                now=now,
            )

        _mark_deleted(listing, now=now, actor=actor)


    elif isinstance(obj, ListingFile):
        reference = ListingFile.all_objects.only("listing_id").get(
            pk=obj.pk,
        )

        listing = Listing.all_objects.select_for_update().get(
            pk=reference.listing_id,
        )
        attachment = ListingFile.all_objects.select_for_update().get(
            pk=obj.pk,
            listing_id=listing.pk,
        )

        if listing.user_id != actor.pk and not actor.is_superuser:
            raise PermissionDenied(
                _("This file belongs to another user's listing.")
            )

        if attachment.deleted_at is not None:
            return 0, {}

        _mark_deleted(attachment, now=timezone.now(), actor=actor)


    elif isinstance(obj, Booking):
        # Локальные импорты предотвращают циклическую зависимость.
        from apps.bookings.services.state import lock_booking
        from apps.bookings.services.dates import validate_confirmed_change_deadline

        listing, booking = lock_booking(obj.pk)

        if booking.user_id != actor.pk and not actor.is_superuser:
            raise PermissionDenied(_("This booking belongs to another user."))

        if booking.deleted_at is not None:
            return 0, {}

        now = timezone.now()
        validate_confirmed_change_deadline(listing, booking, now=now)

        _cancel_booking(
            booking,
            reason=DecisionReason.USER_CANCELLED,
            now=now,
        )
        _mark_deleted(booking, now=now, actor=actor)

    elif isinstance(obj, Review):
        review = Review.all_objects.select_for_update().get(pk=obj.pk)

        if review.booking.user_id != actor.pk and not actor.is_superuser:
            raise PermissionDenied(_("This review belongs to another user."))

        if review.deleted_at is not None:
            return 0, {}

        _mark_deleted(review, now=timezone.now(), actor=actor)

    else:
        raise TypeError(_("Soft deletion is not supported for this model."))

    # Возвращаем число удалённых корневых объектов.
    return 1, {obj._meta.label: 1}
