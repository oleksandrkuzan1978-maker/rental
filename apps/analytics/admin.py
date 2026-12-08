# Просмотр статистики без ручного создания и изменения событий.
"""Display recorded statistics without allowing manual event creation or editing."""

from __future__ import annotations

from django.http import HttpRequest


from django.contrib import admin

from apps.base.admin import SuperUserDeleteAdminMixin

from .models import ListingView, SearchHistory


class StatisticsAdmin(SuperUserDeleteAdminMixin):
    # Разрешить просмотр событий и физическое удаление суперпользователю.
    """Allow inspection and permission-checked permanent deletion of recorded events."""

    list_filter = ("created_at",)
    ordering = ("-created_at", "pk")

    def has_add_permission(self, request: HttpRequest) -> bool:
        # События создаются приложением, а не формой админки.
        """Disable manual creation of analytics events in Django admin."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: ListingView | SearchHistory | None = None) -> bool:
        # Запретить стандартное изменение записанных событий.
        """Disable standard editing of recorded analytics events."""
        return False


@admin.register(ListingView)
class ListingViewAdmin(StatisticsAdmin):
    # Просмотр открытий объявлений с поиском по объявлению.
    """Display counted listing views with listing search."""

    list_display = ("id", "listing", "created_at")
    list_select_related = ("listing",)
    search_fields = (
        "=listing__id", "listing__title",
        "listing__user__name", "=listing__user__id", "listing__user__email",
    )


@admin.register(SearchHistory)
class SearchHistoryAdmin(StatisticsAdmin):
    # Просмотр поисковых событий с поиском по фразе и пользователю.
    """Display recorded search phrases with user and phrase search."""

    list_display = ("id", "user", "query", "created_at")
    list_select_related = ("user",)
    search_fields = ("query", "user__name", "=user__id", "user__email")
