"""Мягкое удаление и восстановление отзывов."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404

from rest_framework import serializers
from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from apps.bookings.models import Booking

from ..models import Review
from ..serializers import ReviewSerializer


class ReviewDeleteView(DestroyAPIView):
    """Мягко удалить собственный отзыв."""
    serializer_class = ReviewSerializer
    filter_backends = []

    def get_queryset(self):
        """Выбрать собственные неудалённые отзывы."""
        return Review.objects.filter(booking__user=self.request.user)

    def perform_destroy(self, instance):
        """Удалить отзыв через существующий сервис."""
        try:
            instance.soft_delete(actor=self.request.user)
        except (Review.DoesNotExist, Booking.DoesNotExist) as error:
            raise Http404("Review or booking not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error


class ReviewRestoreView(GenericAPIView):
    """Восстановить собственный мягко удалённый отзыв."""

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

        try:
            review = review.restore(actor=request.user)
        except (Review.DoesNotExist, Booking.DoesNotExist) as error:
            raise Http404("Review or booking not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error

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
