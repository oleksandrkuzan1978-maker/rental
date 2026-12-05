# Конфигурация приложения бронирований.
"""Configure the Django application for booking requests."""

from __future__ import annotations

from django.apps import AppConfig


class BookingsConfig(AppConfig):
    # Настройки приложения бронирований.
    """Register the Django application for booking requests."""

    name = 'apps.bookings'

    def ready(self) -> None:
        # Подключить обработчики сигналов.
        """Connect booking status and notification signal handlers."""
        from . import signals
