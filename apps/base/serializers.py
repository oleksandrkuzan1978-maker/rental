"""Expose user contacts according to each record's visibility flags."""

from __future__ import annotations

from apps.bookings.models import Booking
from apps.listings.models import Listing

from rest_framework import serializers

class ContactModelSerializer(serializers.ModelSerializer):
    # Контакты пользователя с учётом настроек их показа.
    """Read contact details from the related user when their visibility is enabled."""

    contact_phone = serializers.SerializerMethodField()
    contact_email = serializers.SerializerMethodField()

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