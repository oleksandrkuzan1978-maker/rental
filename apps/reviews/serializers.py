"""Serialize public reviews and route review changes through their services."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from apps.bookings.models import Booking
from apps.reviews.models import Review
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.serializers import as_serializer_error

from .services import create_review, update_review


class ReviewSerializer(serializers.ModelSerializer):
    # Публичный отзыв без контактных данных и сведений о бронировании.
    """Expose a public review without booking identifiers or contact details."""

    author_name = serializers.CharField(source="booking.user.name", read_only=True)

    class Meta:
        # Поля публичного представления отзыва.
        """Define the model and fields exposed by this serializer."""

        model = Review
        fields = ("id", "author_name", "rating", "comment", "created_at")
        read_only_fields = fields


class ReviewCreateSerializer(serializers.ModelSerializer):
    # Принять данные и создать отзыв через сервис.
    """Accept a booking, rating, and comment for a new review."""

    class Meta:
        # Поля создания отзыва.
        """Define the model and fields exposed by this serializer."""

        model = Review
        fields = ("id", "booking", "rating", "comment")
        read_only_fields = ("id",)

    def create(self, validated_data: dict[str, Any]) -> Review:
        # Создать отзыв на собственную завершённую бронь.
        """Create a review for the user's own completed booking through the service."""
        booking = validated_data["booking"]

        try:
            return create_review(
                user=self.context["request"].user,
                booking_id=booking.pk,
                rating=validated_data["rating"],
                comment=validated_data.get("comment", ""),
            )

        except Booking.DoesNotExist:
            raise serializers.ValidationError({
                "booking": _("The booking no longer exists."),
            }) from None

        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error


class ReviewUpdateSerializer(serializers.ModelSerializer):
    # Изменить оценку и комментарий через сервис отзывов.
    """Accept changes to a review's rating and comment."""

    class Meta:
        # Разрешить обновление оценки и текста отзыва.
        """Define the model and fields exposed by this serializer."""

        model = Review
        fields = ['rating', 'comment']

    def update(self, instance: Review, validated_data: dict[str, Any]) -> Review:
        # Сохранить изменения, оставив не переданные поля прежними.
        """Save review changes while keeping fields omitted from the request unchanged."""
        try:
            return update_review(user=self.context["request"].user,
                                 review_id=instance.pk,
                                 rating=validated_data.get("rating", instance.rating),
                                 comment=validated_data.get("comment", instance.comment),)
        except (Review.DoesNotExist, Booking.DoesNotExist) as error:
            raise Http404("Review or booking not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(as_serializer_error(error)) from error



class PrivateReviewSerializer(ReviewSerializer):
    """Expose related object identifiers only in the private review API."""

    booking_id = serializers.UUIDField(read_only=True)
    listing_id = serializers.UUIDField(source="booking.listing_id", read_only=True)
    listing_title = serializers.CharField(source="booking.listing.title", read_only=True)

    class Meta(ReviewSerializer.Meta):
        """Extend public review fields with private navigation details."""

        fields = ReviewSerializer.Meta.fields + ("booking_id", "listing_id", "listing_title")
        read_only_fields = fields
