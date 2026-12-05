"""Текстовая главная страница проекта."""

from __future__ import annotations

from django.http import HttpRequest

from django.http import HttpResponse

def index(request: HttpRequest) -> HttpResponse:
    """Вернуть текст главной страницы проекта."""
    return HttpResponse("Главная страница")