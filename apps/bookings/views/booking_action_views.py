"""Отмена, завершение, мягкое удаление и восстановление бронирований."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import serializers
from rest_framework.generics import DestroyAPIView, GenericAPIView
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

from apps.listings.models import Listing

from ..models import Booking
from ..serializers import BookingSerializer
from ..services import cancel_booking, complete_booking


class BookingOperationView(GenericAPIView):
    """Общие настройки и обработка ошибок операций с бронированием."""

    serializer_class = BookingSerializer
    filter_backends = []

    def get_queryset(self):
        """Выбрать собственные неудалённые бронирования."""
        return Booking.objects.filter(user=self.request.user)

    def run_operation(self, operation, **kwargs):
        """Вызвать операцию и преобразовать ожидаемые ошибки для API."""
        try:
            return operation(**kwargs)
        except (Booking.DoesNotExist, Listing.DoesNotExist) as error:
            raise Http404("Booking or listing not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(as_serializer_error(error)) from error


class BookingCancelView(BookingOperationView):
    """Отменить собственное бронирование."""

    def post(self, request, *args, **kwargs):
        """Выполнить отмену и вернуть актуальное состояние брони."""
        booking = self.get_object()

        booking = self.run_operation(cancel_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


class BookingCompleteView(BookingOperationView):
    """Завершить бронирование собственного объявления."""

    def get_queryset(self):
        """Выбрать бронирования своих объявлений."""
        return Booking.objects.filter(listing__user=self.request.user,)

    def post(self, request, *args, **kwargs):
        """Завершить бронь и вернуть её актуальное состояние."""
        booking = self.get_object()

        booking = self.run_operation(complete_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


class BookingDeleteView(BookingOperationView, DestroyAPIView):
    """Мягко удалить собственное бронирование."""

    def perform_destroy(self, instance):
        """Удалить запись через существующий сервис."""
        self.run_operation(instance.soft_delete, actor=self.request.user,)


class BookingRestoreView(BookingOperationView):
    """Восстановить собственное бронирование в истории."""

    def get_queryset(self):
        """Выбрать собственные мягко удалённые бронирования."""
        return Booking.deleted_objects.filter(user=self.request.user)

    def post(self, request, *args, **kwargs):
        """Восстановить запись без возобновления бронирования."""
        booking = self.get_object()

        booking = self.run_operation(booking.restore, actor=request.user,)

        return Response(self.get_serializer(booking).data)
