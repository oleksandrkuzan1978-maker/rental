"""Общая обработка ошибок сервисных операций в API."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework.exceptions import ValidationError
from rest_framework.serializers import as_serializer_error


class ServiceOperationMixin:
    """Преобразовать ожидаемые ошибки сервиса в ответы HTTP 400 и 404."""

    not_found_exceptions = ()
    not_found_message = "Not found."

    def run_operation(self, operation, **kwargs):
        """Выполнить операцию, сохранив её результат."""
        try:
            return operation(**kwargs)
        except self.not_found_exceptions as error:
            raise Http404(self.not_found_message) from error
        except DjangoValidationError as error:
            raise ValidationError(as_serializer_error(error)) from error
