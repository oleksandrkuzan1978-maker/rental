"""Мягкое удаление, восстановление и список удалённых объявлений."""

from __future__ import annotations

from django.db.models import QuerySet
from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.base.views import ServiceOperationMixin, SoftDeleteMixin

from ..models import Listing
from ..serializers import DeletedListingListSerializer, ListingSerializer


class MyDeletedListingListView(ListAPIView):
    """Вернуть собственные мягко удалённые объявления."""
    serializer_class = DeletedListingListSerializer
    filter_backends = []
    def get_queryset(self) -> QuerySet[Listing]:
        """Выбрать удалённые объявления владельца и неудалённые вложения."""
        return (Listing.deleted_objects.filter(user=self.request.user)
                .select_related("city", "city_district").order_by("-created_at", "pk"))


class ListingDeleteView(SoftDeleteMixin, DestroyAPIView):
    """Мягко удалить собственное объявление."""
    not_found_exceptions = (Listing.DoesNotExist,)
    not_found_message = "Listing not found."

    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Listing]:
        """Ограничить выборку собственными неудалёнными объявлениями."""
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()
        return Listing.objects.filter(user=self.request.user)


class ListingRestoreView(ServiceOperationMixin, GenericAPIView):
    """Восстановить собственное мягко удалённое объявление."""
    not_found_exceptions = (Listing.DoesNotExist,)
    not_found_message = "Listing not found."

    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Listing]:
        """Ограничить выборку собственными удалёнными объявлениями."""
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()
        return Listing.deleted_objects.filter(user=self.request.user)

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Восстановить объявление и сообщить об отсутствующих файлах."""
        listing = self.get_object()
        missing_files = []

        listing = self.run_operation(listing.restore, actor=request.user, warnings=missing_files)

        # self.get_serializer() автоматически передаёт контекст запроса,
        # необходимый, в том числе для формирования ссылок на файлы.
        return Response({"listing": self.get_serializer(listing).data,
                         "warnings": [{**attachment, "message": ("The file could not be restored because "
                        "it is missing from storage."), } for attachment in missing_files]})
