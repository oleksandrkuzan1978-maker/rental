"""API отзывов о недвижимости."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.db.models import Q

from rest_framework.generics import (CreateAPIView, ListAPIView, UpdateAPIView,
                                     DestroyAPIView, RetrieveAPIView, GenericAPIView)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from apps.listings.models import Listing
from apps.bookings.models import Booking
from apps.listings.utils.choices import ListingStatus

from .models import Review
from .serializers import (ReviewCreateSerializer, ReviewSerializer, ReviewUpdateSerializer, )


class ListingReviewListView(ListAPIView):
    """Вернуть публичные отзывы доступного объявления."""

    serializer_class = ReviewSerializer
    permission_classes = [AllowAny]
    filter_backends = []

    def get_queryset(self):
        """Проверить доступность объявления и получить его отзывы."""
        listing = get_object_or_404(
            Listing.objects,
            pk=self.kwargs["listing_id"],
            status=ListingStatus.PUBLISHED,
            user__is_active=True,
            user__deleted_at__isnull=True,
        )

        return (
            Review.objects
            .filter(booking__listing_id=listing.pk)
            .select_related("booking__user")
            .order_by("-created_at", "pk")
        )


class ReviewCreateView(CreateAPIView):
    """Создать отзыв на собственное завершённое бронирование."""
    serializer_class = ReviewCreateSerializer


class ReviewUpdateView(UpdateAPIView):
    """Изменить оценку и комментарий собственного отзыва."""
    serializer_class = ReviewUpdateSerializer
    filter_backends = []

    def get_queryset(self):
        """Разрешить редактирование собственных неудалённых отзывов."""
        return Review.objects.filter(booking__user=self.request.user)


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


class ReviewDetailView(RetrieveAPIView):
    """Показать отзыв автору или владельцу объявления."""

    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = []

    def get_queryset(self):
        return (
            Review.objects
            .filter(
                Q(booking__user=self.request.user)
                | Q(booking__listing__user=self.request.user)
            )
            .select_related("booking__user")
        )








