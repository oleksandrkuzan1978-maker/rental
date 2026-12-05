"""Загрузка, мягкое удаление, восстановление и просмотр удалённых вложений."""

from __future__ import annotations

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from rest_framework.generics import CreateAPIView, DestroyAPIView, GenericAPIView, ListAPIView

from apps.base.views import RestoreMixin, SoftDeleteMixin

from ..models import Listing, ListingFile
from ..serializers import ListingFileCreateSerializer, ListingFileSerializer


class ListingFileCreateView(CreateAPIView):
    """Загрузить вложение в собственное неудалённое объявление."""

    serializer_class = ListingFileCreateSerializer


class ListingFileDeleteView(SoftDeleteMixin, DestroyAPIView):
    """Мягко удалить вложение собственного объявления."""
    not_found_exceptions = (ListingFile.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "File or listing not found."


    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        """Разрешить доступ к неудалённым вложениям своих объявлений."""
        if getattr(self, "swagger_fake_view", False):
            return ListingFile.objects.none()
        return ListingFile.objects.filter(
            listing__user=self.request.user,
        )


class ListingFileRestoreView(RestoreMixin, GenericAPIView):
    """Восстановить вложение собственного объявления."""
    not_found_exceptions = (ListingFile.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "File or listing not found."


    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        """Разрешить доступ к удалённым вложениям своих объявлений."""
        if getattr(self, "swagger_fake_view", False):
            return ListingFile.objects.none()
        return ListingFile.deleted_objects.filter(
            listing__user=self.request.user,
        )


class MyDeletedListingFileListView(ListAPIView):
    """Вернуть удалённые вложения собственного объявления."""
    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        """Проверить владельца объявления и выбрать удалённые вложения."""
        listing = get_object_or_404(Listing.all_objects,
                                    pk=self.kwargs['listing_id'],
                                    user=self.request.user,)
        return (ListingFile.deleted_objects
                .filter(listing=listing)
                .order_by("-deleted_at", "pk"))
