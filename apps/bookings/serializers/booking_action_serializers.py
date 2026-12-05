# Редактирование бронирований и решение владельца.
"""Validate booking edits, price acceptance, and owner decisions."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from ..models import Booking
from ..services import update_booking
from ..services.exceptions import PriceConfirmationRequired
from ..utils.choices import Status
from ..utils.variables import EDITABLE_BOOKING_FIELDS
from .booking_serializers import BookingSerializer


class BookingUpdateSerializer(serializers.ModelSerializer):
    """Accept editable request fields, submission state, and explicit price acceptance."""

    accepted_total_price = serializers.DecimalField(
        max_digits=Booking._meta.get_field("total_price").max_digits,
        decimal_places=Booking._meta.get_field("total_price").decimal_places,
        required=False,
        write_only=True,
    )

    status = serializers.ChoiceField(
        choices=(Status.DRAFT, Status.PENDING), required=False,
    )

    class Meta:
        """Define the model and fields exposed by this serializer."""

        model = Booking
        fields = (*EDITABLE_BOOKING_FIELDS, "status", "accepted_total_price")

    def update(self, instance: Booking, validated_data: dict[str, Any]) -> Booking:
        """Apply changes through the booking service and expose any required price consent."""
        accepted_total_price = validated_data.pop("accepted_total_price", None)
        try:
            return update_booking(
                user=self.context["request"].user,
                booking_id=instance.pk,
                changes=validated_data,
                accepted_total_price=accepted_total_price,
            )
        except Booking.DoesNotExist as error:
            raise Http404("Booking not found.") from error
        except PriceConfirmationRequired as error:
            raise serializers.ValidationError({
                "code": "price_confirmation_required",
                "detail": error.messages[0],
                "current_total_price": format(error.current_total_price, ".2f"),
                "proposed_total_price": format(error.proposed_total_price, ".2f"),
            }) from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error

    def to_representation(self, instance: Booking) -> dict[str, Any]:
        """Return the updated booking using the standard booking representation."""
        return BookingSerializer(
            instance,
            context=self.context,
        ).data


class BookingDecisionSerializer(serializers.Serializer):
    # Решение владельца по ожидающей заявке.
    """Accept the owner's boolean approval decision."""

    approve = serializers.BooleanField()
