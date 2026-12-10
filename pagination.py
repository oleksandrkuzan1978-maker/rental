# Пагинация списков в REST API проекта rental.
"""Build paginated API responses with page information and navigation links."""

from __future__ import annotations

from typing import Any


from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

class RentalPageNumberPagination(PageNumberPagination):
    # Пагинация по номерам страниц с настраиваемым размером страницы.
    """Paginate lists with a configurable page size and a fixed maximum size."""

    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 20

    def get_paginated_response_schema(self, schema):
        """Document every field returned by this pagination class."""
        response = super().get_paginated_response_schema(schema)
        for name in ("page", "page_size", "total_pages"):
            response["properties"][name] = {"type": "integer"}
            response["required"].append(name)
        return response

    def get_paginated_response(self, data: list[Any]) -> Response:
        # Вернуть данные страницы, её номер, размеры и ссылки.
        """Return the page data, record count, page numbers, and navigation links."""
        return Response({
            'count': self.page.paginator.count,
            'results': data,
            'page': self.page.number,
            'page_size': self.page.paginator.per_page,
            'total_pages': self.page.paginator.num_pages,
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
        })

