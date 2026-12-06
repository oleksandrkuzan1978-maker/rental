"""Serialize public reviews and route review changes through their services."""

from __future__ import annotations

from typing import Any

from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status
from apps.reviews.models import Review
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.serializers import as_serializer_error

from .services import create_review, update_review
from .variables import REVIEW_CREATION_PERIOD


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
    """Expose private review navigation, deadlines, and permitted author actions."""

    available_actions = serializers.SerializerMethodField()
    review_period_ends_at = serializers.SerializerMethodField()
    booking_id = serializers.UUIDField(read_only=True)
    listing_id = serializers.UUIDField(source="booking.listing_id", read_only=True)
    listing_title = serializers.CharField(source="booking.listing.title", read_only=True)

    def get_review_period_ends_at(self, obj: Review) -> str | None:
        """Expose the review window without disclosing it in public review responses."""
        if obj.booking.decided_at is None:
            return None
        deadline = obj.booking.decided_at + REVIEW_CREATION_PERIOD
        return serializers.DateTimeField().to_representation(deadline)

    def get_available_actions(self, obj: Review) -> list[str]:
        """Describe permitted author actions; services still validate every write."""
        request = self.context.get("request")
        user = request.user if request else None
        if (user is None or not user.is_authenticated or not user.is_active
                or user.deleted_at is not None or obj.booking.user_id != user.pk):
            return []
        booking = obj.booking
        in_period = (booking.decided_at is not None
                     and timezone.now() <= booking.decided_at + REVIEW_CREATION_PERIOD)
        booking_allows_review = booking.deleted_at is None and booking.status == Status.COMPLETED
        if obj.deleted_at is not None:
            can_restore = user.is_superuser or (not obj.restore_requires_superuser and in_period)
            return ["restore"] if booking_allows_review and can_restore else []
        return (["edit"] if booking_allows_review and in_period else []) + ["delete"]

    class Meta(ReviewSerializer.Meta):
        """Extend public review fields with private navigation details."""

        fields = ReviewSerializer.Meta.fields + (
            "booking_id", "listing_id", "listing_title",
            "available_actions", "review_period_ends_at",
        )
        read_only_fields = fields
