# Отмена, завершение, мягкое удаление и восстановление бронирований.
"""Cancel, complete, soft-delete, and restore bookings through their services."""

from __future__ import annotations


from django.db.models import Q, QuerySet
from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from ..serializers import BookingResponseSerializer

from rest_framework.generics import DestroyAPIView, GenericAPIView
from rest_framework.request import Request
from rest_framework.response import Response

from apps.listings.models import Listing

from apps.base.views import RestoreMixin, ServiceOperationMixin, SoftDeleteMixin

from ..models import Booking
from ..serializers import BookingSerializer
from ..services import cancel_booking, complete_booking


class BookingOperationView(ServiceOperationMixin, GenericAPIView):
    # Общие настройки и обработка ошибок операций с бронированием.
    """Share booking serialization, ownership filtering, and service-error handling."""

    not_found_exceptions = (Booking.DoesNotExist, Listing.DoesNotExist)
    not_found_message = "Booking or listing not found."


    serializer_class = BookingSerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать собственные неудалённые бронирования.
        """Return the current tenant's undeleted bookings."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.select_related("user", "listing", "reviews").filter(user=self.request.user)

@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: BookingResponseSerializer}))
class BookingCancelView(BookingOperationView):
    # Отменить бронь от имени арендатора или владельца объявления.
    """Cancel a booking on behalf of its tenant or listing owner."""

    def get_queryset(self) -> QuerySet[Booking]:
        # Разрешить доступ арендатору и владельцу объявления.
        """Allow access to the booking's tenant and the listing owner."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.select_related("user", "listing", "reviews").filter(
            Q(user=self.request.user)
            | Q(listing__user=self.request.user)
        )

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Выполнить отмену и вернуть актуальное состояние брони.
        """Cancel the booking and return its current state."""
        booking = self.get_object()

        booking = self.run_operation(cancel_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: BookingResponseSerializer}))
class BookingCompleteView(BookingOperationView):
    # Завершить бронирование собственного объявления.
    """Complete a booking for a listing owned by the current user."""

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать бронирования своих объявлений.
        """Return bookings for the current user's listings."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.select_related("user", "listing", "reviews").filter(listing__user=self.request.user)

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Завершить бронь и вернуть её актуальное состояние.
        """Complete the booking and return its current state."""
        booking = self.get_object()

        booking = self.run_operation(complete_booking, user=request.user, booking_id=booking.pk,)

        return Response(self.get_serializer(booking).data)


class BookingDeleteView(SoftDeleteMixin, BookingOperationView, DestroyAPIView):
    # Мягко удалить собственное бронирование.
    """Soft-delete the current tenant's booking using the shared deletion rules."""


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={200: BookingResponseSerializer}))
class BookingRestoreView(RestoreMixin, BookingOperationView):
    # Восстановить собственное бронирование в истории.
    """Restore a deleted booking to the current tenant's history."""

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать собственные мягко удалённые бронирования.
        """Restrict restoration to the current tenant's deleted bookings."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.deleted_objects.select_related("user", "listing", "reviews").filter(user=self.request.user)
