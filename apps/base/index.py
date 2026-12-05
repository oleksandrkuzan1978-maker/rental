# Текстовая главная страница проекта.
"""Serve the project's text-only home page."""

from __future__ import annotations

from django.http import HttpRequest

from django.http import HttpResponse

def index(request: HttpRequest) -> HttpResponse:
    # Вернуть текст главной страницы проекта.
    """Return the text response for the project home page."""
    return HttpResponse("Главная страница")