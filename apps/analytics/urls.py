"""Маршруты поисковой статистики."""

from django.urls import path
from .views import PopularSearchListView

urlpatterns = [
    path('popular-searches/', PopularSearchListView.as_view(), name='popular-search-list'),
]