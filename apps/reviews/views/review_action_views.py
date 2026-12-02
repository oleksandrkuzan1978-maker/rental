"""Мягкое удаление и восстановление отзывов."""


from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.response import Response

from apps.bookings.models import Booking

from apps.base.views import ServiceOperationMixin

from ..models import Review
from ..serializers import ReviewSerializer


class ReviewDeleteView(ServiceOperationMixin, DestroyAPIView):
    """Мягко удалить собственный отзыв."""
    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."

    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self):
        """Выбрать собственные неудалённые отзывы."""
        return Review.objects.filter(booking__user=self.request.user)

    def perform_destroy(self, instance):
        """Удалить отзыв через существующий сервис."""
        self.run_operation(instance.soft_delete, actor=self.request.user)


class ReviewRestoreView(ServiceOperationMixin, GenericAPIView):
    """Восстановить собственный мягко удалённый отзыв."""
    not_found_exceptions = (Review.DoesNotExist, Booking.DoesNotExist)
    not_found_message = "Review or booking not found."


    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self):
        """Выбрать собственные удалённые отзывы."""
        return Review.deleted_objects.filter(
            booking__user=self.request.user,
        )

    def post(self, request, *args, **kwargs):
        """Восстановить отзыв и вернуть его данные."""
        review = self.get_object()

        review = self.run_operation(review.restore, actor=request.user)

        return Response(self.get_serializer(review).data)


class MyDeletedReviewListView(ListAPIView):
    """Вернуть собственные мягко удалённые отзывы."""

    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self):
        """Получить удалённые отзывы с заранее загруженным автором."""
        return (
            Review.deleted_objects
            .filter(booking__user=self.request.user)
            .select_related("booking__user")
            .order_by("-deleted_at", "pk")
        )
