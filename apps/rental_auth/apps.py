"""Configure the Django application for registration and JWT authentication."""

from django.apps import AppConfig


class RentalAuthConfig(AppConfig):
    # Конфигурация приложения регистрации и аутентификации.
    """Register the Django application for registration and JWT authentication."""

    name = 'apps.rental_auth'
