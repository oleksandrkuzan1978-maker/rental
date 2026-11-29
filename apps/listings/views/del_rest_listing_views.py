"""Мягкое удаление, восстановление и список удалённых объявлений."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework.exceptions import ValidationError
from rest_framework.generics import DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from ..models import Listing
from ..serializers import DeletedListingListSerializer, ListingSerializer


class MyDeletedListingListView(ListAPIView):
    """Вернуть собственные мягко удалённые объявления."""
    serializer_class = DeletedListingListSerializer
    filter_backends = []
    def get_queryset(self):
        """Выбрать удалённые объявления владельца и неудалённые вложения."""
        return (Listing.deleted_objects.filter(user=self.request.user)
                .select_related("city", "city_district").order_by("-created_at", "pk"))


class ListingDeleteView(DestroyAPIView):
    """Мягко удалить собственное объявление."""
    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self):
        """Ограничить выборку собственными неудалёнными объявлениями."""
        return Listing.objects.filter(user=self.request.user)

    def perform_destroy(self, instance):
        """Вызвать сервис удаления и преобразовать ожидаемые ошибки."""
        try:
            instance.soft_delete(actor=self.request.user)
        except Listing.DoesNotExist as error:
            raise Http404("Listing not found.") from error
        except DjangoValidationError as error:
            raise ValidationError(as_serializer_error(error)) from error


class ListingRestoreView(GenericAPIView):
    """Восстановить собственное мягко удалённое объявление."""
    serializer_class = ListingSerializer
    filter_backends = []

    def get_queryset(self):
        """Ограничить выборку собственными удалёнными объявлениями."""
        return Listing.deleted_objects.filter(user=self.request.user)

    def post(self, request, *args, **kwargs):
        """Восстановить объявление и сообщить об отсутствующих файлах."""
        listing = self.get_object()
        missing_files = []

        try:
            listing=listing.restore(actor=request.user, warnings=missing_files,)
        except Listing.DoesNotExist as error:
            raise Http404("Listing not found.") from error
        except DjangoValidationError as error:
            raise ValidationError(as_serializer_error(error)) from error

        # self.get_serializer() автоматически передаёт контекст запроса,
        # необходимый, в том числе для формирования ссылок на файлы.
        return Response({"listing": self.get_serializer(listing).data,
                         "warnings": [{**attachment, "message": ("The file could not be restored because "
                        "it is missing from storage."), } for attachment in missing_files]})
