# Настройки статистики.
"""Define the search-statistics and listing-view counting settings."""

POPULAR_SEARCH_LIMIT = 10

LISTING_VIEW_INTERVAL = 30 * 60  # 30 минут
VISITOR_COOKIE_AGE = 30 * 24 * 60 * 60  # 30 дней. Cookie хранит идентификатор браузера,
                                        # а интервал повторного учёта определяется отдельно.