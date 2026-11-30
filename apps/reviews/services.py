"""Создание и редактирование отзывов."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user
from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status

from .models import Review
from .variables import REVIEW_CREATION_PERIOD


def is_booking_tenant(*, user, booking):
    """Проверить, что пользователь является арендатором брони."""
    return user.is_authenticated and booking.user_id == user.pk


def _validate_review_booking(*, user, booking):
    """Проверить право создания или редактирования отзыва."""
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

    if booking.decided_at is None:
        raise ValidationError(
            _("The booking completion time is not recorded.")
        )

    if timezone.now() > booking.decided_at + REVIEW_CREATION_PERIOD:
        raise ValidationError(
            _("The period for creating or editing a review has expired.")
        )


@transaction.atomic
def create_review(*, user, booking_id, rating, comment=""):
    """Создать отзыв на собственную завершённую бронь."""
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
def update_review(*, user, review_id, rating, comment=""):
    """Изменить собственный неудалённый отзыв."""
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