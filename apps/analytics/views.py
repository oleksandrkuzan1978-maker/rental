"""Expose popular search phrases and the current user's search history."""

from __future__ import annotations

from django.db.models import QuerySet

from django.db.models import Count
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from .models import SearchHistory
from .serializers import PopularSearchSerializer, SearchHistorySerializer
from .variables import POPULAR_SEARCH_LIMIT

class PopularSearchListView(ListAPIView):
    # Вернуть наиболее часто использованные поисковые фразы.
    """List the most frequently recorded nonempty search phrases."""

    serializer_class = PopularSearchSerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    filter_backends = []

    def get_queryset(self) -> QuerySet[SearchHistory, dict[str, str | int]]:
        # Сгруппировать историю по фразе и посчитать события поиска.
        """Group searches by phrase and return the most frequent phrase-count rows."""
        return (SearchHistory.objects.order_by()
                .exclude(query="")
                .values("query")
                .annotate(search_count=Count("pk"))
                .order_by("-search_count", "query")[:POPULAR_SEARCH_LIMIT])


class MySearchHistoryListView(ListAPIView):
    # Вернуть историю поисков авторизованного пользователя.
    """List search events recorded for the authenticated user."""

    serializer_class = SearchHistorySerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[SearchHistory]:
        # Выбрать собственные поисковые события, начиная с последних.
        """Return the user's search events, newest first."""
        return SearchHistory.objects.filter(user=self.request.user).order_by("-created_at", "pk")



