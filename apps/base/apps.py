"""Configure the Django application for shared application components."""

from django.apps import AppConfig


class BaseConfig(AppConfig):
    # Конфигурация приложения общих компонентов проекта.
    """Register the Django application for shared application components."""

    name = 'apps.base'
