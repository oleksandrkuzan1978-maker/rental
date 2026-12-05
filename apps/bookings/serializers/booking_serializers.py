# Создание и представление бронирований.
"""Validate booking creation and serialize booking details and permitted contacts."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error
from ..services.capabilities import available_booking_actions
from ..services.dates import cancellation_deadline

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
    available_actions = serializers.SerializerMethodField()
    cancellation_deadline = serializers.SerializerMethodField()
    review_id = serializers.SerializerMethodField()
    review_deleted = serializers.SerializerMethodField()
    listing_title = serializers.CharField(source="listing.title", read_only=True)
    listing_owner_id = serializers.UUIDField(source="listing.user_id", read_only=True)
    tenant_name = serializers.CharField(source="user.name", read_only=True)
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
            "available_actions", "cancellation_deadline", "review_id", "review_deleted",
            "listing_title", "listing_owner_id", "tenant_name",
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
            raise serializers.ValidationError(as_serializer_error(error)) from error

    def get_available_actions(self, obj: Booking) -> list[str]:
        """Describe currently permitted operations without replacing service checks."""
        request = self.context.get("request")
        return available_booking_actions(obj, request.user if request else None)

    def get_cancellation_deadline(self, obj: Booking) -> str | None:
        """Expose the cutoff only while the booking is confirmed."""
        if obj.status != Status.CONFIRMED:
            return None
        return serializers.DateTimeField().to_representation(cancellation_deadline(obj.listing, obj))

    def get_review_id(self, obj: Booking) -> str | None:
        """Include an existing review even when it is soft deleted."""
        review = getattr(obj, "reviews", None)
        return str(review.pk) if review else None

    def get_review_deleted(self, obj: Booking) -> bool:
        """Tell the client whether an existing review is in the recycle bin."""
        review = getattr(obj, "reviews", None)
        return review is not None and review.deleted_at is not None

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


class BookingResponseSerializer(BookingSerializer):
    """Describe every server-assigned status in booking responses."""

    available_actions = serializers.ListField(child=serializers.CharField(), read_only=True)
    status = serializers.ChoiceField(choices=Status.choices, read_only=True)
    cancellation_deadline = serializers.DateTimeField(read_only=True, allow_null=True)
    review_id = serializers.UUIDField(read_only=True, allow_null=True)

    def to_representation(self, instance: Booking) -> dict[str, Any]:
        """Use the standard representation while documenting explicit output types."""
        return BookingSerializer(instance, context=self.context).data
