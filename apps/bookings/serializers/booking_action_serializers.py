"""Редактирование бронирований и решение владельца."""
from django.http import Http404
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from ..models import Booking
from ..services import update_booking
from ..utils.choices import Status
from ..utils.variables import EDITABLE_BOOKING_FIELDS
from .booking_serializers import BookingSerializer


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
        except Booking.DoesNotExist as error:
            raise Http404("Booking not found.") from error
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
