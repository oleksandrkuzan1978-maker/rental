"""Просмотр статистики без ручного создания и изменения событий."""

from __future__ import annotations

from django.http import HttpRequest


from django.contrib import admin

from apps.base.admin import SuperuserDeleteAdminMixin

from .models import ListingView, SearchHistory


class StatisticsAdmin(SuperuserDeleteAdminMixin):
    """Разрешить просмотр событий и физическое удаление суперпользователю."""

    list_filter = ("created_at",)
    ordering = ("-created_at", "pk")

    def has_add_permission(self, request: HttpRequest) -> bool:
        """События создаются приложением, а не формой админки."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: ListingView | SearchHistory | None = None) -> bool:
        """Запретить стандартное изменение записанных событий."""
        return False


@admin.register(ListingView)
class ListingViewAdmin(StatisticsAdmin):
    """Просмотр открытий объявлений с поиском по объявлению."""

    list_display = ("id", "listing", "created_at")
    list_select_related = ("listing",)
    search_fields = ("=listing__id", "listing__title")


@admin.register(SearchHistory)
class SearchHistoryAdmin(StatisticsAdmin):
    """Просмотр поисковых событий с поиском по фразе и пользователю."""

    list_display = ("id", "user", "query", "created_at")
    list_select_related = ("user",)
    search_fields = ("user__email", "query")
