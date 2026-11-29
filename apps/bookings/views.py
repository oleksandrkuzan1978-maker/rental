"""API создания, просмотра и рассмотрения заявок на бронирование."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import Http404

from rest_framework.serializers import as_serializer_error
from rest_framework import serializers
from rest_framework.generics import (
    CreateAPIView,
    GenericAPIView,
    RetrieveAPIView, UpdateAPIView, ListAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Booking
from .serializers import (
    BookingDecisionSerializer,
    BookingSerializer,
    BookingUpdateSerializer,
)
from .services import cancel_booking, complete_booking, decide_booking
from apps.listings.models import Listing


class BookingCreateView(CreateAPIView):
    """Создание заявку текущего пользователя на бронирование."""
    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated,)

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
                        | Q(listing__user=self.request.user)))


class BookingDecisionView(GenericAPIView):
    """Принять решение владельца по ожидающей заявке."""
    serializer_class = BookingDecisionSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self):
        """Разрешить доступ к заявкам на собственные объявления."""
        return Booking.objects.filter(
            listing__user=self.request.user,
        )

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
        return Booking.objects.filter(listing__user=self.request.user).select_related("user")


class BookingCancelView(GenericAPIView):
    """Отменить собственное бронирование через сервис."""

    serializer_class = BookingSerializer
    filter_backends = []

    def get_queryset(self):
        """Разрешить доступ только к собственным неудалённым броням."""
        return Booking.objects.filter(user=self.request.user)

    def post(self, request, *args, **kwargs):
        """Отменить бронь и вернуть её фактическое состояние."""
        booking = self.get_object()

        try:
            booking = cancel_booking(
                user=request.user,
                booking_id=booking.pk,
            )
        except (Booking.DoesNotExist, Listing.DoesNotExist) as error:
            raise Http404("Booking or listing not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error

        return Response(self.get_serializer(booking).data)


class BookingCompleteView(GenericAPIView):
    """Завершить бронирование от имени владельца объявления."""

    serializer_class = BookingSerializer
    filter_backends = []

    def get_queryset(self):
        """Разрешить доступ к неудалённым броням собственных объявлений."""
        return Booking.objects.filter(
            listing__user=self.request.user,
        )

    def post(self, request, *args, **kwargs):
        """Завершить бронь и вернуть её фактическое состояние."""
        booking = self.get_object()

        try:
            booking = complete_booking(
                booking_id=booking.pk,
                user=request.user,
            )
        except (Booking.DoesNotExist, Listing.DoesNotExist) as error:
            raise Http404("Booking or listing not found.") from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                as_serializer_error(error)
            ) from error

        return Response(self.get_serializer(booking).data)