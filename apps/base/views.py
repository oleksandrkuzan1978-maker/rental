"""Общая обработка ошибок сервисных операций в API."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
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


class SoftDeleteMixin(ServiceOperationMixin):
    """Мягко удалить объект от имени текущего пользователя."""

    def perform_destroy(self, instance):
        self.run_operation(instance.soft_delete, actor=self.request.user)


class RestoreMixin(ServiceOperationMixin):
    """Восстановить объект и вернуть его данные."""

    def post(self, request, *args, **kwargs):
        instance = self.get_object()
        instance = self.run_operation(instance.restore, actor=request.user)
        return Response(self.get_serializer(instance).data)
