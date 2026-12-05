"""Общая обработка ошибок сервисных операций в API."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TYPE_CHECKING, TypeVar

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error

if TYPE_CHECKING:
    from .models import SoftDeleteModel


OperationResult = TypeVar("OperationResult")


class ServiceOperationMixin:
    """Преобразовать ожидаемые ошибки сервиса в ответы HTTP 400 и 404."""

    not_found_exceptions: tuple[type[Exception], ...] = ()
    not_found_message: str = "Not found."

    def run_operation(
        self, operation: Callable[..., OperationResult], **kwargs: Any,
    ) -> OperationResult:
        """Выполнить операцию, сохранив её результат."""
        try:
            return operation(**kwargs)
        except self.not_found_exceptions as error:
            raise Http404(self.not_found_message) from error
        except DjangoValidationError as error:
            raise ValidationError(as_serializer_error(error)) from error


class SoftDeleteMixin(ServiceOperationMixin):
    """Мягко удалить объект от имени текущего пользователя."""

    def perform_destroy(self, instance: SoftDeleteModel) -> None:
        self.run_operation(instance.soft_delete, actor=self.request.user)


class RestoreMixin(ServiceOperationMixin):
    """Восстановить объект и вернуть его данные."""

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        instance = self.get_object()
        instance = self.run_operation(instance.restore, actor=request.user)
        return Response(self.get_serializer(instance).data)
