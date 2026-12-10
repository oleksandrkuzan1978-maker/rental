# Мягкое удаление и восстановление отзывов.
"""Soft-delete, restore, and list deleted reviews owned by the current user."""

from __future__ import annotations



from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from django.db.models import QuerySet

from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView

from apps.bookings.models import Booking

from apps.base.views import RestoreMixin, SoftDeleteMixin

from ..models import Review
from ..serializers import ReviewSerializer, PrivateReviewSerializer


class ReviewDeleteView(SoftDeleteMixin, DestroyAPIView):
    # Мягко удалить собственный отзыв.
    """Soft-delete the current user's review through the shared deletion service."""

    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."

    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        # Выбрать собственные неудалённые отзывы.
        """Return undeleted reviews for the current user's bookings."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.objects.filter(booking__user=self.request.user)


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: PrivateReviewSerializer}))
class ReviewRestoreView(RestoreMixin, GenericAPIView):
    # Восстановить собственный мягко удалённый отзыв.
    """Restore the current user's deleted review through the shared restoration service."""

    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."


    serializer_class = PrivateReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        # Выбрать собственные удалённые отзывы.
        """Return deleted reviews for the current user's bookings."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.deleted_objects.filter(
            booking__user=self.request.user,
        )


class MyDeletedReviewListView(ListAPIView):
    # Вернуть собственные мягко удалённые отзывы.
    """List the current user's soft-deleted reviews."""

    serializer_class = PrivateReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        # Получить удалённые отзывы с заранее загруженным автором.
        """Return the user's deleted reviews with their author details."""
        return (
            Review.deleted_objects
            .filter(booking__user=self.request.user)
            .select_related("booking__user", "booking__listing")
            .order_by("-deleted_at", "pk")
        )
