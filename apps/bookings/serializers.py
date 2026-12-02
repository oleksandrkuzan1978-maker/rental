from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from apps.base.serializers import ContactModelSerializer
from .models import Booking
from .services import create_booking, update_booking
from .utils.variables import EDITABLE_BOOKING_FIELDS
from .utils.choices import Status


class BookingSerializer(ContactModelSerializer):
    """Создание и представление бронирования."""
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
    def create(self, validated_data):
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

    def _contacts_are_available(self, booking):
        """Разрешить выдачу контактов автору либо после подтверждения брони."""
        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            return False

        return (
                booking.user_id == request.user.pk
                or booking.status in (Status.CONFIRMED, Status.COMPLETED)
        )

    def get_contact_phone(self, obj):
        """Вернуть телефон только при разрешённом раскрытии контактов."""
        if not self._contacts_are_available(obj):
            return ""

        return super().get_contact_phone(obj)

    def get_contact_email(self, obj):
        """Вернуть email только при разрешённом раскрытии контактов."""
        if not self._contacts_are_available(obj):
            return ""

        return super().get_contact_email(obj)


class BookingUpdateSerializer(serializers.ModelSerializer):
    status = serializers.ChoiceField(
        choices=(Status.DRAFT, Status.PENDING), required=False,
    )

    class Meta:
        model = Booking
        fields = (*EDITABLE_BOOKING_FIELDS, "status")

    def update(self, instance, validated_data):
        try:
            return update_booking(
                user=self.context["request"].user,
                booking_id=instance.pk,
                changes=validated_data,
            )
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error

    def to_representation(self, instance):
        return BookingSerializer(
            instance,
            context=self.context,
        ).data


class BookingDecisionSerializer(serializers.Serializer):
    """Решение владельца по ожидающей заявке."""

    approve = serializers.BooleanField()