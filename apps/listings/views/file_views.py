# Загрузка, мягкое удаление, восстановление и просмотр удалённых вложений.
"""Upload, soft-delete, restore, and list deleted listing attachments."""

from __future__ import annotations

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from rest_framework.parsers import FormParser, MultiPartParser
from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from rest_framework.generics import CreateAPIView, DestroyAPIView, GenericAPIView, ListAPIView

from apps.base.views import RestoreMixin, SoftDeleteMixin

from ..models import Listing, ListingFile
from ..serializers import ListingFileCreateSerializer, ListingFileSerializer


class ListingFileCreateView(CreateAPIView):
    # Загрузить вложение в собственное неудалённое объявление.
    """Upload an attachment through the ownership-checked serializer."""

    serializer_class = ListingFileCreateSerializer
    parser_classes = (MultiPartParser, FormParser)


class ListingFileDeleteView(SoftDeleteMixin, DestroyAPIView):
    # Мягко удалить вложение собственного объявления.
    """Soft-delete an attachment of a listing owned by the current user."""

    not_found_exceptions = (ListingFile.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "File or listing not found."


    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        # Разрешить доступ к неудалённым вложениям своих объявлений.
        """Return undeleted attachments belonging to the user's listings."""
        if getattr(self, "swagger_fake_view", False):
            return ListingFile.objects.none()
        return ListingFile.objects.filter(
            listing__user=self.request.user,
        )


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: ListingFileSerializer}))
class ListingFileRestoreView(RestoreMixin, GenericAPIView):
    # Восстановить вложение собственного объявления.
    """Restore an attachment of a listing owned by the current user."""

    not_found_exceptions = (ListingFile.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "File or listing not found."


    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        # Разрешить доступ к удалённым вложениям своих объявлений.
        """Return deleted attachments belonging to the user's listings."""
        if getattr(self, "swagger_fake_view", False):
            return ListingFile.objects.none()
        return ListingFile.deleted_objects.filter(
            listing__user=self.request.user,
        )


class MyDeletedListingFileListView(ListAPIView):
    # Вернуть удалённые вложения собственного объявления.
    """List deleted attachments of one of the user's listings."""

    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[ListingFile]:
        # Проверить владельца объявления и выбрать удалённые вложения.
        """Verify listing ownership and return its deleted attachments."""
        listing = get_object_or_404(Listing.all_objects,
                                    pk=self.kwargs['listing_id'],
                                    user=self.request.user,)
        return (ListingFile.deleted_objects
                .filter(listing=listing)
                .order_by("-deleted_at", "pk"))
