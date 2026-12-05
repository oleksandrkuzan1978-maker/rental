"""Configure the Django application for listings and location directories."""

from __future__ import annotations

from django.apps import AppConfig


class ListingsConfig(AppConfig):
    # Конфигурация приложения объявлений.
    """Register the Django application for listings and location directories."""

    name = "apps.listings"

    def ready(self) -> None:
        # Подключить обработчики удаления вложений.
        """Connect the signal handler that removes permanently deleted attachment files."""
        from . import signals
