from __future__ import annotations

from django.db.models import QuerySet

from django.db.models import Count
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from .models import SearchHistory
from .serializers import PopularSearchSerializer, SearchHistorySerializer
from .variables import POPULAR_SEARCH_LIMIT

class PopularSearchListView(ListAPIView):
    """Вернуть наиболее часто использованные поисковые фразы."""
    serializer_class = PopularSearchSerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    filter_backends = []

    def get_queryset(self) -> QuerySet[SearchHistory, dict[str, str | int]]:
        """Сгруппировать историю по фразе и посчитать события поиска."""
        return (SearchHistory.objects.order_by()
                .exclude(query="")
                .values("query")
                .annotate(search_count=Count("pk"))
                .order_by("-search_count", "query")[:POPULAR_SEARCH_LIMIT])


class MySearchHistoryListView(ListAPIView):
    """Вернуть историю поисков авторизованного пользователя."""

    serializer_class = SearchHistorySerializer
    filter_backends = []

    def get_queryset(self) -> QuerySet[SearchHistory]:
        """Выбрать собственные поисковые события, начиная с последних."""
        return SearchHistory.objects.filter(user=self.request.user).order_by("-created_at", "pk")



