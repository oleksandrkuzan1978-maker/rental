# Сериализаторы поисковой статистики.
"""Validate search phrases and serialize search statistics and history."""
from rest_framework import serializers
from .models import SearchHistory

class SearchQuerySerializer(serializers.Serializer):
    # Проверить поисковую фразу перед сохранением истории.
    """Validate an optional search phrase before recording it."""

    search = serializers.CharField(required=False, allow_blank=True, max_length=255,)


class PopularSearchSerializer(serializers.Serializer):
    # Представить популярную фразу и количество поисков.
    """Expose a search phrase and its number of recorded searches."""

    query = serializers.CharField(read_only=True)
    search_count = serializers.IntegerField(read_only=True)


class SearchHistorySerializer(serializers.ModelSerializer):
    # Представить одно событие поиска текущего пользователя.
    """Expose a read-only search-history entry."""

    class Meta:
        # Поля личной истории, доступные только для чтения.
        """Define the model and fields exposed by this serializer."""

        model = SearchHistory
        fields = ("id", "query", "created_at")
        read_only_fields = fields



