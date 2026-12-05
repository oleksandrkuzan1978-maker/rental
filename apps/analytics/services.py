"""Count listing views and search events with optional filters."""

from __future__ import annotations

from uuid import UUID

from .models import ListingView, SearchHistory


def count_listing_views(*, listing_id: UUID | str | None = None) -> int:
    # Посчитать все просмотры или просмотры одного объявления.
    """Count all recorded views or the views of one listing."""
    views = ListingView.objects.all()

    if listing_id is not None:
        views = views.filter(listing_id=listing_id)

    return views.count()


def count_search_history(*, user_id: UUID | str | None = None, query: str | None = None) -> int:
    # Посчитать поисковые запросы с необязательными фильтрами.
    """Count search events, optionally filtering by user and exact search phrase."""
    history = SearchHistory.objects.all()

    if user_id is not None:
        history = history.filter(user_id=user_id)

    if query is not None:
        history = history.filter(query=query)

    return history.count()