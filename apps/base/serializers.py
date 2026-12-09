"""Expose user contacts according to each record's visibility flags."""

from __future__ import annotations
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status
from apps.listings.models import Listing

from rest_framework import serializers

class ContactModelSerializer(serializers.ModelSerializer):
    # Контакты пользователя с учётом настроек их показа.
    """Read contact details from the related user when their visibility is enabled."""

    contact_phone = serializers.SerializerMethodField()
    contact_email = serializers.SerializerMethodField()

    def _contacts_are_available(self, obj: Listing | Booking) -> bool:
        """Allow own contacts or disclosure during a confirmed stay."""
        request = self.context.get("request")
        if request is None:
            return False

        user = request.user
        if not user.is_authenticated or not user.is_active or user.deleted_at is not None:
            return False

        if obj.user_id == user.pk:
            return True

        if obj.deleted_at is not None:
            return False

        today = timezone.localdate()

        if isinstance(obj, Booking):
            return (
                    obj.status == Status.CONFIRMED
                    and obj.start_date <= today
                    and obj.listing.user_id == user.pk
                    and obj.listing.deleted_at is None
            )

        if isinstance(obj, Listing):
            return Booking.objects.filter(
                listing_id=obj.pk,
                user_id=user.pk,
                status=Status.CONFIRMED,
                start_date__lte=today,
            ).exists()

        return False

    def to_representation(self, instance):
        """Hide both contact values unless the current viewer may access them."""
        data = super().to_representation(instance)
        if not self._contacts_are_available(instance):
            data["contact_phone"] = ""
            data["contact_email"] = ""
        return data

    def get_contact_phone(self, obj: Listing | Booking) -> str:
        """Return the user's phone number or an empty string when it is hidden."""
        if obj.show_phone:
            return obj.user.phone
        return ""

    def get_contact_email(self, obj: Listing | Booking) -> str:
        """Return the user's email address or an empty string when it is hidden."""
        if obj.show_email:
            return obj.user.email
        return ""
