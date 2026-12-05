# Создание и редактирование отзывов.
"""Create and update reviews for completed bookings within the allowed period."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user
from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status

from .models import Review
from .validators import validate_review_period

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser

    from apps.users.models import User


def is_booking_tenant(*, user: User | AnonymousUser, booking: Booking) -> bool:
    # Проверить, что пользователь является арендатором брони.
    """Return whether an authenticated user is the tenant of the booking."""
    return user.is_authenticated and booking.user_id == user.pk


def _validate_review_booking(*, user: User, booking: Booking) -> None:
    # Проверить право создания или редактирования отзыва.
    """Require an owned, undeleted, completed booking within the review period."""
    if not is_booking_tenant(user=user, booking=booking):
        raise PermissionDenied(
            _("You can only manage reviews for your own bookings.")
        )

    if booking.deleted_at is not None:
        raise ValidationError(
            _("Reviews for deleted bookings cannot be created or edited.")
        )

    if booking.status != Status.COMPLETED:
        raise ValidationError(
            _("Only completed bookings can be reviewed.")
        )

    validate_review_period(booking)


@transaction.atomic
def create_review(
    *, user: User, booking_id: UUID | str, rating: int, comment: str = "",
) -> Review:
    # Создать отзыв на собственную завершённую бронь.
    """Create a validated review for the user's own completed booking."""
    user = lock_active_user(user=user)

    booking = Booking.all_objects.select_for_update().get(
        pk=booking_id,
    )

    _validate_review_booking(user=user, booking=booking)

    review = Review(
        booking=booking,
        rating=rating,
        comment=comment,
    )
    review.full_clean()
    review.save()

    return review


@transaction.atomic
def update_review(
    *, user: User, review_id: UUID | str, rating: int, comment: str = "",
) -> Review:
    # Изменить собственный неудалённый отзыв.
    """Update an owned, undeleted review while holding booking and review locks."""
    user = lock_active_user(user=user)

    reference = Review.all_objects.only("booking_id").get(
        pk=review_id,
    )

    booking = Booking.all_objects.select_for_update().get(
        pk=reference.booking_id,
    )
    review = Review.all_objects.select_for_update().get(
        pk=review_id,
        booking_id=booking.pk,
    )

    _validate_review_booking(user=user, booking=booking)

    if review.deleted_at is not None:
        raise ValidationError(
            _("A deleted review cannot be edited.")
        )

    review.booking = booking
    review.rating = rating
    review.comment = comment

    review.full_clean()
    review.save(update_fields=[
        "rating",
        "comment",
        "updated_at",
    ])

    return review
