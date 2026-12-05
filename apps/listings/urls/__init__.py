# Маршруты объявлений, вложений и операций удаления и восстановления.
"""Combine listing, attachment, deletion, and restoration API routes."""

from .del_rest_urls import urlpatterns as del_rest_patterns
from .file_urls import urlpatterns as file_patterns
from .listing_urls import urlpatterns as listing_patterns

urlpatterns = [*listing_patterns, *del_rest_patterns, *file_patterns]
