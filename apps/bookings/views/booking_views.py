"""Создание, просмотр, редактирование и рассмотрение бронирований."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import Http404

from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle
from rest_framework import serializers
from rest_framework.generics import (
    CreateAPIView, GenericAPIView, ListAPIView, RetrieveAPIView, UpdateAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import Booking
from ..serializers import BookingDecisionSerializer, BookingSerializer, BookingUpdateSerializer
from ..services import decide_booking
from ..utils.choices import Status


BOOKING_WRITE_THROTTLES = (
    *api_settings.DEFAULT_THROTTLE_CLASSES,
    ScopedRateThrottle,
)

class BookingCreateView(CreateAPIView):
    """Создание заявку текущего пользователя на бронирование."""
    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated,)
    throttle_classes = BOOKING_WRITE_THROTTLES
    throttle_scope = "booking_hour"

    def perform_create(self, serializer):
        """Назначить арендатором авторизованного пользователя."""
        serializer.save(user=self.request.user)


class BookingDetailView(RetrieveAPIView):
    """Показать заявку её арендатору или владельцу объявления."""
    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Доступ к заявке на бронь разрешён, если пользователь
        является арендатором заявки либо владельцем объявления"""
        return (Booking.objects.all().select_related('user')
                .filter(Q(user=self.request.user)
                        | (Q(listing__user=self.request.user)
                           & ~Q(status=Status.DRAFT))))


class BookingDecisionView(GenericAPIView):
    """Принять решение владельца по ожидающей заявке."""
    serializer_class = BookingDecisionSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Разрешить доступ к заявкам на собственные объявления."""
        return Booking.objects.filter(
            listing__user=self.request.user,
        ).exclude(status=Status.DRAFT)

    def patch(self, request, *args, **kwargs):
        """Подтвердить или отклонить заявку через сервис."""
        # get_object ищет заявку только в разрешённой выборке.
        booking = self.get_object()
        # Проверяем наличие и корректность поля approve.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            booking = decide_booking(
                user=request.user,
                booking_id=booking.pk,
                approve=serializer.validated_data["approve"],
            )
        except Booking.DoesNotExist:
            # Заявка могла исчезнуть между чтением и вызовом сервиса.
            raise Http404 from None
        except DjangoValidationError as error:
            # Превращаем ошибку сервиса в ответ HTTP 400.
            detail = (
                error.message_dict
                if hasattr(error, "message_dict")
                else {"non_field_errors": error.messages}
            )
            raise serializers.ValidationError(detail) from error

        # Возвращаем фактический результат принятия решения.
        return Response(
            BookingSerializer(
                booking,
                context=self.get_serializer_context(),
            ).data
        )

class BookingUpdateView(UpdateAPIView):
    serializer_class = BookingUpdateSerializer
    permission_classes = (IsAuthenticated,)
    throttle_classes = BOOKING_WRITE_THROTTLES
    throttle_scope = "booking_hour"

    def get_queryset(self):
        return Booking.objects.all().filter(user=self.request.user)


class MyBookingListView(ListAPIView):
    """Вернуть собственные неудалённые бронирования арендатора."""
    serializer_class = BookingSerializer
    filterset_fields = ("status",)
    ordering_fields = ("created_at", "start_date", "end_date")
    ordering = ("-created_at", "pk")

    def get_queryset(self):
        """Выбрать бронирования текущего пользователя."""
        return Booking.objects.filter(user=self.request.user).select_related("user")


class IncomingBookingListView(MyBookingListView):
    """Вернуть неудалённые заявки на объявления текущего владельца."""
    def get_queryset(self):
        """Выбрать бронирования собственных объявлений."""
        return (Booking.objects.filter(listing__user=self.request.user)
                .exclude(status=Status.DRAFT).select_related("user"))


class MyDeletedBookingListView(MyBookingListView):
    """Вернуть собственные мягко удалённые бронирования."""
    ordering = ("-deleted_at", "pk")

    def get_queryset(self):
        """Выбрать удалённые бронирования текущего арендатора."""
        return Booking.deleted_objects.filter(user=self.request.user).select_related("user")



