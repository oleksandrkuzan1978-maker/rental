# Создание, просмотр, редактирование и рассмотрение бронирований.
"""Create, retrieve, edit, list, and decide booking requests."""

from __future__ import annotations


from django.db.models import Q, QuerySet
from django.utils.decorators import method_decorator
from drf_yasg.utils import swagger_auto_schema
from ..serializers import BookingResponseSerializer

from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.generics import (
    CreateAPIView, GenericAPIView, ListAPIView, RetrieveAPIView, UpdateAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.base.views import ServiceOperationMixin

from ..models import Booking
from ..serializers import BookingDecisionSerializer, BookingSerializer, BookingUpdateSerializer
from ..services import decide_booking
from ..utils.choices import Status


BOOKING_WRITE_THROTTLES = (
    *api_settings.DEFAULT_THROTTLE_CLASSES,
    ScopedRateThrottle,
)

@method_decorator(name="post", decorator=swagger_auto_schema(responses={201: BookingResponseSerializer}))
class BookingCreateView(CreateAPIView):
    # Создание заявку текущего пользователя на бронирование.
    """Create a booking request for the authenticated user."""

    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated,)
    throttle_classes = BOOKING_WRITE_THROTTLES
    throttle_scope = "booking_hour"

    def perform_create(self, serializer: BookingSerializer) -> None:
        # Назначить арендатором авторизованного пользователя.
        """Assign the authenticated user as the new booking's tenant."""
        serializer.save(user=self.request.user)


@method_decorator(name="get", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer}))
class BookingDetailView(RetrieveAPIView):
    # Показать заявку её арендатору или владельцу объявления.
    """Retrieve a booking visible to its tenant or listing owner."""

    serializer_class = BookingSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self) -> QuerySet[Booking]:
        # Доступ к заявке на бронь разрешён, если пользователь
        # является арендатором заявки либо владельцем объявления
        """Allow tenants to read their requests and owners to read non-draft requests."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return (Booking.objects.all().select_related("user", "listing", "reviews")
                .filter(Q(user=self.request.user)
                        | (Q(listing__user=self.request.user)
                           & ~Q(status=Status.DRAFT))))


@method_decorator(name="patch", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer}))
class BookingDecisionView(ServiceOperationMixin, GenericAPIView):
    # Принять решение владельца по ожидающей заявке.
    """Apply the listing owner's decision through the booking service."""

    not_found_exceptions = (Booking.DoesNotExist,)
    not_found_message = "Not found."

    serializer_class = BookingDecisionSerializer
    permission_classes = (IsAuthenticated,)

    def get_queryset(self) -> QuerySet[Booking]:
        # Разрешить доступ к заявкам на собственные объявления.
        """Return non-draft requests for listings owned by the current user."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.filter(
            listing__user=self.request.user,
        ).exclude(status=Status.DRAFT)

    def patch(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Подтвердить или отклонить заявку через сервис.
        """Validate the approval flag and return the resulting booking state."""
        # get_object ищет заявку только в разрешённой выборке.
        booking = self.get_object()
        # Проверяем наличие и корректность поля approve.
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = self.run_operation(decide_booking, user=request.user, booking_id=booking.pk, approve=serializer.validated_data['approve'])

        # Возвращаем фактический результат принятия решения.
        return Response(
            BookingSerializer(
                booking,
                context=self.get_serializer_context(),
            ).data
        )

@method_decorator(name="patch", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer}))
@method_decorator(name="put", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer}))
class BookingUpdateView(UpdateAPIView):
    """Update an owned booking through the request-editing serializer."""

    serializer_class = BookingUpdateSerializer
    permission_classes = (IsAuthenticated,)
    throttle_classes = BOOKING_WRITE_THROTTLES
    throttle_scope = "booking_hour"

    def get_queryset(self) -> QuerySet[Booking]:
        """Restrict booking editing to requests created by the current user."""
        if getattr(self, "swagger_fake_view", False):
            return Booking.objects.none()
        return Booking.objects.select_related("user", "listing", "reviews").filter(user=self.request.user)


@method_decorator(name="get", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer(many=True)}))
class MyBookingListView(ListAPIView):
    # Вернуть собственные неудалённые бронирования арендатора.
    """List the current tenant's undeleted booking requests."""

    serializer_class = BookingSerializer
    filterset_fields = ("status",)
    ordering_fields = ("created_at", "start_date", "end_date")
    ordering = ("-created_at", "pk")

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать бронирования текущего пользователя.
        """Return the user's undeleted requests with tenant details."""
        return Booking.objects.filter(user=self.request.user).select_related("user", "listing", "reviews")


@method_decorator(name="get", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer(many=True)}))
class IncomingBookingListView(MyBookingListView):
    # Вернуть неудалённые заявки на объявления текущего владельца.
    """List non-draft requests for listings owned by the current user."""

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать бронирования собственных объявлений.
        """Return incoming requests without exposing tenants' drafts."""
        return (Booking.objects.filter(listing__user=self.request.user)
                .exclude(status=Status.DRAFT).select_related("user", "listing", "reviews"))


@method_decorator(name="get", decorator=swagger_auto_schema(responses={200: BookingResponseSerializer(many=True)}))
class MyDeletedBookingListView(MyBookingListView):
    # Вернуть собственные мягко удалённые бронирования.
    """List the current tenant's soft-deleted booking requests."""

    ordering = ("-deleted_at", "pk")

    def get_queryset(self) -> QuerySet[Booking]:
        # Выбрать удалённые бронирования текущего арендатора.
        """Return the user's deleted requests with tenant details."""
        return Booking.deleted_objects.filter(user=self.request.user).select_related("user", "listing", "reviews")



