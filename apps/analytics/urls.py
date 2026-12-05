# Маршруты поисковой статистики.
"""Route popular-search and personal search-history API requests."""

from django.urls import path
from .views import MySearchHistoryListView, PopularSearchListView

urlpatterns = [
    path('popular-searches/', PopularSearchListView.as_view(), name='popular-search-list'),
    path('search-history/mine/', MySearchHistoryListView.as_view(), name='my_search_history'),
]