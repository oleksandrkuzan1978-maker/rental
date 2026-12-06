"""Define booking statuses and the reasons for booking decisions."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class Status(models.TextChoices):
    # Допустимые статусы бронирования.
    """List the supported states of a booking request."""

    DRAFT = "draft", _("Draft")
    PENDING = "pending", _("Pending")
    CONFIRMED = "confirmed", _("Confirmed")
    REJECTED = "rejected", _("Rejected")
    CANCELLED = "cancelled", _("Cancelled") # отменено
    COMPLETED = "completed", _("Completed") # завершено


class DecisionReason(models.TextChoices):
    # Причины подтверждения и отклонения заявки.
    """Describe why a booking was confirmed, rejected, or cancelled."""

    AUTO_CONFIRMED = "auto_confirmed", _("Automatically confirmed")
    OWNER_CONFIRMED = "owner_confirmed", _("Confirmed by the owner")
    OWNER_CANCELLED = "owner_cancelled", _("Cancelled by the listing owner")
    AUTO_COMPLETED = "auto_completed", _("Automatically completed")
    OWNER_COMPLETED = "owner_completed", _("Completed by the listing owner")

    CAPACITY_EXCEEDED = "capacity_exceeded", _("Guest capacity exceeded")
    PETS_NOT_ALLOWED = "pets_not_allowed", _("Pets are not allowed")
    DATES_UNAVAILABLE = "dates_unavailable", _("Dates are no longer available")
    LISTING_UNAVAILABLE = "listing_unavailable", _("Listing is unavailable")
    OWNER_REJECTED = "owner_rejected", _("Rejected by the owner")
    REVIEW_TIMEOUT = "review_timeout", _("Owner response deadline expired")

    USER_CANCELLED = "user_cancelled", _("Cancelled by the tenant")

    ACCOUNT_DELETED = "account_deleted", _("Cancelled because an account was deleted")