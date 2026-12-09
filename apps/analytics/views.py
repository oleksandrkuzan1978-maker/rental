"""Expose popular search phrases and the current user's search history."""

from __future__ import annotations

from django.db.models import QuerySet

from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend

from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from .models import SearchHistory
from .serializers import PopularSearchSerializer, SearchHistorySerializer
from .variables import POPULAR_SEARCH_LIMIT
from .filters import SearchHistoryFilter

class PopularSearchListView(ListAPIView):
    # Вернуть наиболее часто использованные поисковые фразы.
    """List the most frequently recorded nonempty search phrases."""

    serializer_class = PopularSearchSerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    filter_backends = (DjangoFilterBackend,)
    filterset_class = SearchHistoryFilter

    def get_queryset(self):
        return SearchHistory.objects.exclude(query="")

    def filter_queryset(self, queryset):
        return (
            super().filter_queryset(queryset)
            .order_by()
            .values("query")
            .annotate(search_count=Count("pk"))
            .order_by("-search_count", "query")[:POPULAR_SEARCH_LIMIT])

class MySearchHistoryListView(ListAPIView):
    # Вернуть историю поисков авторизованного пользователя.
    """List search events recorded for the authenticated user."""

    serializer_class = SearchHistorySerializer
    filterset_class = SearchHistoryFilter
    search_fields = ("query",)
    ordering_fields = ("created_at",)
    ordering = ("-created_at", "pk")

    def get_queryset(self) -> QuerySet[SearchHistory]:
        # Выбрать собственные поисковые события, начиная с последних.
        """Return the user's search events, newest first."""
        return SearchHistory.objects.filter(user=self.request.user)



