from django.db.models import Count
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from .models import SearchHistory
from .serializers import PopularSearchSerializer
from .variables import POPULAR_SEARCH_LIMIT

class PopularSearchListView(ListAPIView):
    """Вернуть наиболее часто использованные поисковые фразы."""
    serializer_class = PopularSearchSerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        """Сгруппировать историю по фразе и посчитать события поиска."""
        return (SearchHistory.objects.order_by()
                .exclude(query="")
                .values("query")
                .annotate(search_count=Count("pk"))
                .order_by("-search_count", "query")[:POPULAR_SEARCH_LIMIT])
