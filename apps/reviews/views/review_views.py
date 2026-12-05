"""Просмотр, создание и редактирование отзывов."""

from __future__ import annotations


from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    RetrieveAPIView,
    UpdateAPIView,
)
from rest_framework.permissions import AllowAny, IsAuthenticated

from apps.listings.models import Listing
from apps.listings.utils.choices import ListingStatus

from ..models import Review
from ..serializers import (
    ReviewCreateSerializer,
    ReviewSerializer,
    ReviewUpdateSerializer,
)


class ListingReviewListView(ListAPIView):
    """Вернуть публичные отзывы доступного объявления."""

    serializer_class = ReviewSerializer
    permission_classes = [AllowAny]
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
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


class ReviewDetailView(RetrieveAPIView):
    """Показать отзыв автору или владельцу объявления."""

    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return (
            Review.objects
            .filter(
                Q(booking__user=self.request.user)
                | Q(booking__listing__user=self.request.user)
            )
            .select_related("booking__user")
        )


class ReviewCreateView(CreateAPIView):
    """Создать отзыв на собственное завершённое бронирование."""
    serializer_class = ReviewCreateSerializer


class ReviewUpdateView(UpdateAPIView):
    """Изменить оценку и комментарий собственного отзыва."""
    serializer_class = ReviewUpdateSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Разрешить редактирование собственных неудалённых отзывов."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.objects.filter(booking__user=self.request.user)
