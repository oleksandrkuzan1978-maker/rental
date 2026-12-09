# Просмотр, создание и редактирование отзывов.
"""List public reviews and create, retrieve, or edit permitted reviews."""

from __future__ import annotations

from django.db.models import Q, QuerySet
from django.shortcuts import get_object_or_404

from rest_framework.settings import api_settings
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
    PrivateReviewSerializer,
    ReviewCreateSerializer,
    ReviewSerializer,
    ReviewUpdateSerializer,
)
from ..filters import PublicReviewFilter, IncomingReviewFilter

class ListingReviewListView(ListAPIView):
    # Вернуть публичные отзывы доступного объявления.
    """List public reviews for an accessible published listing."""

    serializer_class = ReviewSerializer
    permission_classes = [AllowAny]

    filterset_class = PublicReviewFilter
    search_fields = ("comment",)
    ordering_fields = ("created_at", "rating")
    ordering = ("-created_at", "pk")

    def get_queryset(self) -> QuerySet[Review]:
        # Проверить доступность объявления и получить его отзывы.
        """Verify listing visibility and return its undeleted reviews with author names."""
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
            .select_related("booking__user", "booking__listing")
        )


class MyReviewListView(ListAPIView):
    """List undeleted reviews written by the authenticated user."""

    serializer_class = PrivateReviewSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Return owned reviews without querying related objects for every row."""
        user = self.request.user
        if not user.is_authenticated:
            return Review.objects.none()
        return (Review.objects.filter(booking__user=user)
                .select_related("booking__user", "booking__listing")
                .order_by("-created_at", "pk"))


class IncomingReviewListView(MyReviewListView):
    """List undeleted reviews of listings owned by the authenticated user."""
    filter_backends = api_settings.DEFAULT_FILTER_BACKENDS

    filterset_class = IncomingReviewFilter
    search_fields = ("comment", "booking__listing__title")
    ordering_fields = ("created_at", "rating")
    ordering = ("-created_at", "pk")

    def get_queryset(self) -> QuerySet[Review]:
        """Include private listings but exclude other owners' reviews."""
        user = self.request.user
        if not user.is_authenticated:
            return Review.objects.none()
        return (Review.objects.filter(booking__listing__user=user)
                .select_related("booking__user", "booking__listing"))


class ReviewDetailView(RetrieveAPIView):
    # Показать отзыв автору или владельцу объявления.
    """Retrieve a review for its author or the owner of the related listing."""

    serializer_class = PrivateReviewSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        """Allow access to a review's author and the related listing owner."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return (
            Review.objects
            .filter(
                Q(booking__user=self.request.user)
                | Q(booking__listing__user=self.request.user)
            )
            .select_related("booking__user", "booking__listing")
        )


class ReviewCreateView(CreateAPIView):
    # Создать отзыв на собственное завершённое бронирование.
    """Create a review through the completed-booking review service."""

    serializer_class = ReviewCreateSerializer


class ReviewUpdateView(UpdateAPIView):
    # Изменить оценку и комментарий собственного отзыва.
    """Update the current user's own review rating and comment."""

    serializer_class = ReviewUpdateSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Review]:
        # Разрешить редактирование собственных неудалённых отзывов.
        """Restrict review editing to the user's undeleted reviews."""
        if getattr(self, "swagger_fake_view", False):
            return Review.objects.none()
        return Review.objects.filter(booking__user=self.request.user)
