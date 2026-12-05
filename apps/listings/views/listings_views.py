# Публичный поиск и просмотр объявлений.
"""Search published listings and count eligible listing-detail views."""
from __future__ import annotations

from django.db.models import Count, Prefetch, Q, Avg, QuerySet
from django.utils.decorators import method_decorator
from drf_yasg import openapi
from drf_yasg.utils import swagger_auto_schema
from uuid import uuid4
from django.core.cache import cache

from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from ..filters import ListingFilter
from ..models import Listing, ListingFile
from ..serializers import ListingListSerializer, ListingSerializer
from ..utils.choices import ListingStatus
from apps.analytics.models import ListingView, SearchHistory
from apps.analytics.serializers import SearchQuerySerializer
from apps.analytics.variables import (LISTING_VIEW_INTERVAL, VISITOR_COOKIE_AGE,)


@method_decorator(name="get", decorator=swagger_auto_schema(manual_parameters=[
    openapi.Parameter("include_stats", openapi.IN_QUERY, type=openapi.TYPE_BOOLEAN,
                      description="Include rating, review count and view count without changing ordering."),
]))
class ListingListView(ListAPIView):
    # Вернуть опубликованные объявления активных владельцев.
    """List published listings whose owners are active and not deleted."""

    serializer_class = ListingListSerializer
    permission_classes = [AllowAny]
    filterset_class = ListingFilter

    search_fields = ("title", "description")
    ordering_fields = ("price_per_night", "created_at", "id"
                           , "views_count", "reviews_count",  "average_rating",)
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
    def list(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Вернуть результаты и сохранить непустую фразу поиска.
        """Return search results and record a nonempty search phrase on the first page."""
        serializer = SearchQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)

        response = super().list(request, *args, **kwargs)
        query = serializer.validated_data.get("search", "")

        if request.method == "GET" and query and response.data["page"] == 1: # поле page из RentalPageNumberPagination
            SearchHistory.objects.create(
                user=request.user if request.user.is_authenticated else None,
                query=query,)

        return response

    def get_queryset(self) -> QuerySet[Listing]:
        # Вычислить все показатели при сортировке по одному из них.
        """Add all listing statistics when sorting by rating, views, or review count."""
        queryset = super().get_queryset()

        requested_ordering = {
            field.strip().lstrip("-")
            for field in self.request.query_params.get(
                "ordering", ""
            ).split(",")
        }

        include_stats = self.request.query_params.get("include_stats", "").lower() == "true"
        if include_stats or requested_ordering & {
            "average_rating",
            "views_count",
            "reviews_count",
        }:
            visible_reviews = Q(
                bookings__reviews__deleted_at__isnull=True,
            )

            queryset = queryset.annotate(
                average_rating=Avg(
                    "bookings__reviews__rating",
                    filter=visible_reviews,
                ),
                views_count=Count(
                    "views",
                    distinct=True,
                ),
                reviews_count=Count(
                    "bookings__reviews",
                    filter=visible_reviews,
                    distinct=True,
                ),
            )

        return queryset


# get_view_visitor определяет посетителя и при необходимости устанавливает cookie;
# используется далее в ListingDetailView.retrieve
def get_view_visitor(request: Request, response: Response) -> str:
    # Вернуть идентификатор аккаунта или анонимного браузера.
    """Identify the account or anonymous browser and set a signed cookie when needed."""
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"

    browser_id = request.get_signed_cookie(
        "visitor_id",
        default=None,
        salt="listing-views",
        max_age=VISITOR_COOKIE_AGE,
    )

    if browser_id is None:
        browser_id = uuid4().hex
        response.set_signed_cookie(
            "visitor_id",
            browser_id,
            salt="listing-views",
            max_age=VISITOR_COOKIE_AGE,
            httponly=True,
            secure=request.is_secure(),
            samesite="Lax",
        )

    return f"browser:{browser_id}"


class ListingDetailView(RetrieveAPIView):
    # Вернуть подробную информацию о публичном объявлении.
    """Retrieve the details of an accessible published listing."""

    serializer_class = ListingSerializer
    permission_classes = [AllowAny]

    queryset = (
        Listing.objects
        .filter(
            status=ListingStatus.PUBLISHED,
            user__is_active=True,
            user__deleted_at__isnull=True,
        )
        .select_related("user", "city__state", "city_district")
    )

    def retrieve(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Показать объявление и учесть не повторный просмотр.
        """Return listing details and count eligible views once per configured interval."""
        listing = self.get_object()
        response = Response(self.get_serializer(listing).data)

        if request.method == "GET" and listing.user_id != request.user.pk:
            visitor = get_view_visitor(request, response)
            key = f"listing-view:{listing.pk}:{visitor}"

            if cache.add(key, True, timeout=LISTING_VIEW_INTERVAL):
                ListingView.objects.create(listing=listing)

        return response
