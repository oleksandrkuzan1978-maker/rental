"""Конфигурация приложения бронирований."""

from __future__ import annotations

from django.apps import AppConfig


class BookingsConfig(AppConfig):
    """Настройки приложения бронирований."""

    name = 'apps.bookings'

    def ready(self) -> None:
        """Подключить обработчики сигналов."""
        from . import signals
