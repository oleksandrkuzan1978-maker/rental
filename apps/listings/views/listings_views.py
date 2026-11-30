"""Публичный поиск и просмотр объявлений."""
from http.client import responses

from django.db.models import Prefetch
from django.template.defaulttags import querystring
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.utils.representation import serializer_repr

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
    ordering_fields = ("price_per_night", "created_at", "id")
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
        """Вернуть доступное объявление и зарегистрировать просмотр."""
        response = super().retrieve(request, *args, **kwargs)

        if request.method == "GET":
            ListingView.objects.create(listing_id=self.kwargs["pk"])

        return response
