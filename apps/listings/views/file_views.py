"""Загрузка, мягкое удаление, восстановление и просмотр удалённых вложений."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.generics import CreateAPIView, DestroyAPIView, GenericAPIView, ListAPIView
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from ..models import Listing, ListingFile
from ..serializers import ListingFileCreateSerializer, ListingFileSerializer


class ListingFileCreateView(CreateAPIView):
    """Загрузить вложение в собственное неудалённое объявление."""

    serializer_class = ListingFileCreateSerializer


class ListingFileDeleteView(DestroyAPIView):
    """Мягко удалить вложение собственного объявления."""

    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self):
        """Разрешить доступ к неудалённым вложениям своих объявлений."""
        return ListingFile.objects.filter(
            listing__user=self.request.user,
        )

    def perform_destroy(self, instance):
        """Удалить вложение через существующий сервис."""
        try:
            instance.soft_delete(actor=self.request.user)
        except (ListingFile.DoesNotExist, Listing.DoesNotExist) as error:
            raise Http404("File or listing not found.") from error
        except DjangoValidationError as error:
            raise ValidationError(
                as_serializer_error(error)
            ) from error


class ListingFileRestoreView(GenericAPIView):
    """Восстановить вложение собственного объявления."""

    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self):
        """Разрешить доступ к удалённым вложениям своих объявлений."""
        return ListingFile.deleted_objects.filter(
            listing__user=self.request.user,
        )

    def post(self, request, *args, **kwargs):
        """Восстановить вложение и вернуть его данные."""
        attachment = self.get_object()

        try:
            attachment = attachment.restore(actor=request.user)
        except (ListingFile.DoesNotExist, Listing.DoesNotExist) as error:
            raise Http404("File or listing not found.") from error
        except DjangoValidationError as error:
            raise ValidationError(
                as_serializer_error(error)
            ) from error

        return Response(self.get_serializer(attachment).data)


class MyDeletedListingFileListView(ListAPIView):
    """Вернуть удалённые вложения собственного объявления."""
    serializer_class = ListingFileSerializer
    filter_backends = []

    def get_queryset(self):
        """Проверить владельца объявления и выбрать удалённые вложения."""
        listing = get_object_or_404(Listing.all_objects,
                                    pk=self.kwargs['listing_id'],
                                    user=self.request.user,)
        return (ListingFile.deleted_objects
                .filter(listing=listing)
                .order_by("-deleted_at", "pk"))
