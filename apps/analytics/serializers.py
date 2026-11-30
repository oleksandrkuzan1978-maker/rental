"""Сериализаторы поисковой статистики."""
from rest_framework import serializers


class SearchQuerySerializer(serializers.Serializer):
    """Проверить поисковую фразу перед сохранением истории."""

    search = serializers.CharField(required=False, allow_blank=True, max_length=255,)


class PopularSearchSerializer(serializers.Serializer):
    """Представить популярную фразу и количество поисков."""
    query = serializers.CharField(read_only=True)
    search_count = serializers.IntegerField(read_only=True)

