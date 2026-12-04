"""Общие проверки правил работы с отзывами."""

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .variables import REVIEW_CREATION_PERIOD


def validate_review_period(booking):
    """Проверить срок создания, изменения или восстановления отзыва."""
    if booking.decided_at is None:
        raise ValidationError(
            _("The booking completion time is not recorded.")
        )

    if timezone.now() > booking.decided_at + REVIEW_CREATION_PERIOD:
        raise ValidationError(
            _("The period for creating, editing or restoring a review has expired.")
        )
