# Создание и представление бронирований.
"""Validate booking creation and serialize booking details and permitted contacts."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.base.serializers import ContactModelSerializer

from ..models import Booking
from ..services import create_booking
from ..utils.choices import Status


class BookingSerializer(ContactModelSerializer):
    # Создание и представление бронирования.
    """Create booking requests and expose their current state and permitted contacts."""

    status = serializers.ChoiceField(
        choices=(Status.DRAFT, Status.PENDING), required=False,
    )
    guests_count = serializers.IntegerField(read_only=True)
    # Поле decision_reason_display дает пользователю понятное название причины решения.
    decision_reason_display = serializers.CharField(
        source="get_decision_reason_display",
        read_only=True,
    )

    # Клиент может запросить только черновик или подачу; итог назначает сервис.
    class Meta:
        """Define the model and fields exposed by this serializer."""

        model = Booking
        fields = [
            "id", "user", "listing", "start_date",
            "end_date", "description", "total_price", "status",
            "adults",
            "children",
            "guests_count",
            "has_pets",
            "show_phone", "show_email",
            "contact_phone", "contact_email",
            "requires_owner_approval", "decision_reason",
            "decision_reason_display", "decided_at", "review_deadline",
        ]
        read_only_fields = ["id", "user", "total_price",
                            "decision_reason", "decided_at", "review_deadline",] # поля включаются в ответ,
                                                                # Но переданные клиентом значения
                                                                # игнорируются при проверке входящих данных.
                                                                # Их назначает сервер.
    def create(self, validated_data: dict[str, Any]) -> Booking:
        """Create a request through the booking service and translate validation errors."""
        listing_obj = validated_data.pop("listing")
        try:
            return create_booking(listing_id=listing_obj.pk,
                                  **validated_data)
        except DjangoValidationError as error:
            detail = (
                error.message_dict
                if hasattr(error, "message_dict")
                else {"non_field_errors": error.messages}
            )
            raise serializers.ValidationError(detail) from error

    def _contacts_are_available(self, booking: Booking) -> bool:
        # Разрешить выдачу контактов автору либо после подтверждения брони.
        """Allow contact access to the tenant or after confirmation or completion."""
        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            return False

        return (
                booking.user_id == request.user.pk
                or booking.status in (Status.CONFIRMED, Status.COMPLETED)
        )

    def get_contact_phone(self, obj: Booking) -> str:
        # Вернуть телефон только при разрешённом раскрытии контактов.
        """Return the visible phone number only when contact access is allowed."""
        if not self._contacts_are_available(obj):
            return ""

        return super().get_contact_phone(obj)

    def get_contact_email(self, obj: Booking) -> str:
        # Вернуть email только при разрешённом раскрытии контактов.
        """Return the visible email address only when contact access is allowed."""
        if not self._contacts_are_available(obj):
            return ""

        return super().get_contact_email(obj)
