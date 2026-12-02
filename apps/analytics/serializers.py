"""Сериализаторы поисковой статистики."""
from rest_framework import serializers
from .models import SearchHistory

class SearchQuerySerializer(serializers.Serializer):
    """Проверить поисковую фразу перед сохранением истории."""

    search = serializers.CharField(required=False, allow_blank=True, max_length=255,)


class PopularSearchSerializer(serializers.Serializer):
    """Представить популярную фразу и количество поисков."""
    query = serializers.CharField(read_only=True)
    search_count = serializers.IntegerField(read_only=True)


class SearchHistorySerializer(serializers.ModelSerializer):
    """Представить одно событие поиска текущего пользователя."""
    class Meta:
        """Поля личной истории, доступные только для чтения."""
        model = SearchHistory
        fields = ("id", "query", "created_at")
        read_only_fields = fields



