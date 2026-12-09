from apps.base.filters import CreatedAtDateRangeFilter
from .models import SearchHistory


class SearchHistoryFilter(CreatedAtDateRangeFilter):

    class Meta(CreatedAtDateRangeFilter.Meta):
        model = SearchHistory
