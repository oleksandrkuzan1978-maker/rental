"""Публичный поиск и просмотр объявлений."""
from django.db.models import Count, Prefetch, Q
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from ..filters import ListingFilter
from ..models import Listing, ListingFile
from ..serializers import ListingListSerializer, ListingSerializer
from ..utils.choices import ListingStatus
from apps.analytics.models import ListingView, SearchHistory
from apps.analytics.serializers import SearchQuerySerializer


class ListingListView(ListAPIView):
    """Вернуть опубликованные объявления активных владельцев."""

    serializer_class = ListingListSerializer
    permission_classes = [AllowAny]
    filterset_class = ListingFilter

    search_fields = ("title", "description")
    ordering_fields = ("price_per_night", "created_at", "id", "views_count", "reviews_count",)
    ordering = ("-created_at", "id")

    queryset = (
        Listing.objects
        .filter(
            status=ListingStatus.PUBLISHED,
            user__is_active=True,
            user__deleted_at__isnull=True,
        )
        .defer("description")
        .select_related("city", "city_district")
        .prefetch_related(
            Prefetch(
                "files",
                queryset=ListingFile.objects.order_by("created_at", "pk"),
            )
        )
    )
    def list(self, request, *args, **kwargs):
        """Вернуть результаты и сохранить непустую фразу поиска."""
        serializer = SearchQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        response = super().list(request, *args, **kwargs)
        query = serializer.validated_data.get("search", "")

        if request.method == "GET" and query and response.data["page"] == 1: # поле page из RentalPageNumberPagination
            SearchHistory.objects.create(
                user=request.user if request.user.is_authenticated else None,
                query=query,)

        return response

    def get_queryset(self):
        """Вычислить показатели популярности только для нужной сортировки."""
        queryset = super().get_queryset()

        ordering_fields = {
            field.strip().lstrip("-")
            for field in self.request.query_params.get("ordering", "").split(",")
        }
        if "views_count" in ordering_fields:
            queryset = queryset.annotate(views_count=Count("views", distinct=True),)

        if "reviews_count" in ordering_fields:
            queryset = queryset.annotate(
                reviews_count=Count("bookings__reviews"
                                    , filter=Q(bookings__reviews__deleted_at__isnull=True)
                                    , distinct=True),)
        return queryset


class ListingDetailView(RetrieveAPIView):
    """Вернуть подробную информацию о публичном объявлении."""

    serializer_class = ListingSerializer
    permission_classes = [AllowAny]

    queryset = (
        Listing.objects
        .filter(
            status=ListingStatus.PUBLISHED,
            user__is_active=True,
            user__deleted_at__isnull=True,
        )
        .select_related("user")
    )

    def retrieve(self, request, *args, **kwargs):
        """Вернуть объявление, исключив просмотр владельца из статистики и ограничить повторный учёт просмотров."""
        listing = self.get_object()
        serializer = self.get_serializer(listing)

        if request.method == "GET" and listing.user_id != request.user.pk:
            ListingView.objects.create(listing=listing)

        return Response(serializer.data)
