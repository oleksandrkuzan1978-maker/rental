# Мягкое удаление, восстановление и список удалённых объявлений.
"""Soft-delete listings, restore them, and list deleted owner records."""

from __future__ import annotations

from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from ..serializers.listings_serializers import ListingRestoreResponseSerializer

from django.db.models import QuerySet
from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.base.views import ServiceOperationMixin, SoftDeleteMixin

from ..models import Listing
from ..serializers import DeletedListingListSerializer, ListingSerializer


class MyDeletedListingListView(ListAPIView):
    # Вернуть собственные мягко удалённые объявления.
    """List the current user's soft-deleted listings."""

    serializer_class = DeletedListingListSerializer
    filter_backends = []
    def get_queryset(self) -> QuerySet[Listing]:
        # Выбрать удалённые объявления владельца и неудалённые вложения.
        """Return the user's deleted listings with their location data."""
        return (Listing.deleted_objects.filter(user=self.request.user)
                .select_related("city", "city_district").order_by("-created_at", "pk"))


class ListingDeleteView(SoftDeleteMixin, DestroyAPIView):
    # Мягко удалить собственное объявление.
    """Soft-delete an undeleted listing owned by the current user."""

    not_found_exceptions = (Listing.DoesNotExist,)
    not_found_message = "Listing not found."

    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Listing]:
        # Ограничить выборку собственными неудалёнными объявлениями.
        """Restrict deletion to the current user's undeleted listings."""
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()
        return Listing.objects.filter(user=self.request.user)


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: ListingRestoreResponseSerializer}))
class ListingRestoreView(ServiceOperationMixin, GenericAPIView):
    # Восстановить собственное мягко удалённое объявление.
    """Restore the current user's deleted listing and report missing attachments."""

    not_found_exceptions = (Listing.DoesNotExist,)
    not_found_message = "Listing not found."

    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Listing]:
        # Ограничить выборку собственными удалёнными объявлениями.
        """Restrict restoration to the current user's deleted listings."""
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()
        return Listing.deleted_objects.filter(user=self.request.user)

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Восстановить объявление и сообщить об отсутствующих файлах.
        """Restore the listing and return its data with missing-file warnings."""
        listing = self.get_object()
        missing_files = []

        listing = self.run_operation(listing.restore, actor=request.user, warnings=missing_files)

        # self.get_serializer() автоматически передаёт контекст запроса,
        # необходимый, в том числе для формирования ссылок на файлы.
        return Response({"listing": self.get_serializer(listing).data,
                         "warnings": [{**attachment, "code": "file_missing", "message": ("The file could not be restored because "
                        "it is missing from storage."), } for attachment in missing_files]})
