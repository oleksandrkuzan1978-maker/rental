"""Preserve API errors and expose their codes for client-side translations."""

from typing import Any

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework.exceptions import APIException, NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import exception_handler


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Keep DRF status, headers and details while adding machine-readable codes."""
    if isinstance(exc, Http404):
        exc = NotFound(*(exc.args))
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDenied(*(exc.args))
    response = exception_handler(exc, context)
    if response is not None and isinstance(exc, APIException) and isinstance(response.data, dict):
        codes = exc.get_codes()
        response.data["error_codes"] = codes if isinstance(codes, dict) else {"detail": codes}
    return response
