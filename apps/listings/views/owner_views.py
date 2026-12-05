"""Создание, редактирование и просмотр собственных объявлений."""
from __future__ import annotations

from django.db.models import Prefetch, QuerySet

from rest_framework.generics import (
    CreateAPIView,
    ListAPIView,
    RetrieveUpdateAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle

from ..filters import ListingFilter
from ..models import Listing, ListingFile
from ..serializers import (
    ListingListSerializer,
    ListingSerializer,
)


class ListingCreateView(CreateAPIView):
    """Создать объявление от имени текущего пользователя."""

    serializer_class = ListingSerializer
    permission_classes = [IsAuthenticated]
    throttle_classes = (*api_settings.DEFAULT_THROTTLE_CLASSES, ScopedRateThrottle,)
    throttle_scope = "listing_create"

    def perform_create(self, serializer: ListingSerializer) -> None:
        """Назначить текущего пользователя владельцем объявления."""
        serializer.save(user=self.request.user)


class MyListingListView(ListAPIView):
    """Вернуть собственные неудалённые объявления всех статусов."""

    serializer_class = ListingListSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = ListingFilter

    search_fields = ("title", "description")
    ordering_fields = ("price_per_night", "created_at", "id")
    ordering = ("-created_at", "id")

    def get_queryset(self) -> QuerySet[Listing]:
        """Выбрать объявления текущего пользователя со связанными данными."""
        return (
            Listing.objects
            .filter(user=self.request.user)
            .select_related("city", "city_district")
            .prefetch_related(
                Prefetch(
                    "files",
                    queryset=ListingFile.objects.order_by("created_at", "pk"),
                )
            )
        )


class ListingUpdateView(RetrieveUpdateAPIView):
    """Разрешить владельцу редактировать своё неудалённое объявление."""

    serializer_class = ListingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self) -> QuerySet[Listing]:
        """Ограничить доступ объявлениями текущего пользователя."""
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()
        return (
            Listing.objects
            .filter(user=self.request.user)
            .select_related("user")
        )
