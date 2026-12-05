"""Мягкое удаление и восстановление отзывов."""

from __future__ import annotations



from django.db.models import QuerySet

from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView

from apps.bookings.models import Booking

from apps.base.views import RestoreMixin, SoftDeleteMixin

from ..models import Review
from ..serializers import ReviewSerializer


class ReviewDeleteView(SoftDeleteMixin, DestroyAPIView):
    """Мягко удалить собственный отзыв."""
    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."

    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Выбрать собственные неудалённые отзывы."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.objects.filter(booking__user=self.request.user)


class ReviewRestoreView(RestoreMixin, GenericAPIView):
    """Восстановить собственный мягко удалённый отзыв."""
    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."


    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Выбрать собственные удалённые отзывы."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.deleted_objects.filter(
            booking__user=self.request.user,
        )


class MyDeletedReviewListView(ListAPIView):
    """Вернуть собственные мягко удалённые отзывы."""

    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Получить удалённые отзывы с заранее загруженным автором."""
        return (
            Review.deleted_objects
            .filter(booking__user=self.request.user)
            .select_related("booking__user")
            .order_by("-deleted_at", "pk")
        )
