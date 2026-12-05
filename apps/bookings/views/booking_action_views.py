"""Отмена, завершение, мягкое удаление и восстановление бронирований."""

from __future__ import annotations


from django.db.models import Q, QuerySet

from rest_framework.generics import DestroyAPIView, GenericAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.listings.models import Listing

from apps.base.views import RestoreMixin, ServiceOperationMixin, SoftDeleteMixin

from ..models import Booking
from ..serializers import BookingSerializer
from ..services import cancel_booking, complete_booking


class BookingOperationView(ServiceOperationMixin, GenericAPIView):
    """Общие настройки и обработка ошибок операций с бронированием."""
    not_found_exceptions = (Booking.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "Booking or listing not found."


    serializer_class = BookingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Booking]:
        """Выбрать собственные неудалённые бронирования."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.filter(user=self.request.user)

class BookingCancelView(BookingOperationView):
    """Отменить бронь от имени арендатора или владельца объявления."""

    def get_queryset(self) -> QuerySet[Booking]:
        """Разрешить доступ арендатору и владельцу объявления."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.filter(
            Q(user=self.request.user)
            | Q(listing__user=self.request.user)
        )

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Выполнить отмену и вернуть актуальное состояние брони."""
        booking = self.get_object()

        booking = self.run_operation(cancel_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


class BookingCompleteView(BookingOperationView):
    """Завершить бронирование собственного объявления."""

    def get_queryset(self) -> QuerySet[Booking]:
        """Выбрать бронирования своих объявлений."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.filter(listing__user=self.request.user,)

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Завершить бронь и вернуть её актуальное состояние."""
        booking = self.get_object()

        booking = self.run_operation(complete_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


class BookingDeleteView(SoftDeleteMixin, BookingOperationView, DestroyAPIView):
    """Мягко удалить собственное бронирование."""


class BookingRestoreView(RestoreMixin, BookingOperationView):
    """Восстановить собственное бронирование в истории."""

    def get_queryset(self) -> QuerySet[Booking]:
        """Выбрать собственные мягко удалённые бронирования."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.deleted_objects.filter(user=self.request.user)
