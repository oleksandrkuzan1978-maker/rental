"""Log HTTP response status and processing time through the http logger."""

from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponseBase

import logging
from time import perf_counter

logger = logging.getLogger('http')

class RequestLoggingMiddleware:
    # Middleware для логирования HTTP-запросов и статусов ответов.
    #
    # Перехватывает входящие HTTP-запросы, передаёт их на дальнейшую
    # обработку и записывает в лог HTTP-метод, путь запроса
    # и статус полученного ответа.
    #
    # Логи записываются с уровнем INFO через логгер 'http'.
    """Log completed requests using INFO, WARNING, or ERROR according to response status."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        # Инициализирует middleware.
        # Args:
        #     get_response: Следующий middleware или обработчик Django,
        #         которому передаётся HTTP-запрос.
        """Store the next request handler in the middleware chain."""
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        # Записать результат запроса и время его обработки.
        """Return the response and log its method, path, status, duration, and user ID."""
        started = perf_counter()
        response = self.get_response(request)
        duration_ms = (perf_counter() - started) * 1000

        if response.status_code >= 500:
            level = logging.ERROR
        elif response.status_code >= 400:
            level = logging.WARNING
        else:
            level = logging.INFO

        user_id = getattr(
            getattr(request, "user", None),
            "pk",
            None,
        )

        logger.log(
            level,
            "method=%s path=%r status=%s duration_ms=%.2f user_id=%s",
            request.method,
            request.path,
            response.status_code,
            duration_ms,
            user_id,
        )

        return response


# Что здесь происходит?
# 1. Django передаёт HTTP-запрос в middleware.
# 2. self.get_response(request) передаёт запрос дальше, на обработку.
# 3. Когда Django получает ответ, мы извлекаем его статус.
# 4. logger.info() записывает HTTP-метод, путь и статус ответа.
# 5. return response возвращает ответ пользователю.