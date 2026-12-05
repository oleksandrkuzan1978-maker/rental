# Сериализаторы просмотра и загрузки вложений объявлений.
"""Serialize listing attachments and validate new uploads."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import serializers
from rest_framework.serializers import as_serializer_error

from ..models import Listing, ListingFile
from ..utils.services import add_listing_file


class ListingFileSerializer(serializers.ModelSerializer):
    # Сериализатор файлов, прикреплённых к объявлению.
    """Expose an attachment's identifier, title, and file URL."""

    class Meta:
        # Модель и поля файла в API.
        """Define the model and fields exposed by this serializer."""

        model = ListingFile
        fields = ['id', 'title', 'file']


class ListingFileCreateSerializer(serializers.ModelSerializer):
    # Проверить загрузку вложения и сохранить его через сервис.
    """Accept an attachment title and uploaded file for a listing."""

    class Meta:
        # Принимать название и файл; возвращать также идентификатор.
        """Define the model and fields exposed by this serializer."""

        model = ListingFile
        fields = ('id', "title", 'file')
        read_only_fields = ("id",)

    def create(self, validated_data: dict[str, Any]) -> ListingFile:
        # Добавить файл в объявление от имени текущего пользователя.
        """Upload the file through the ownership-checked attachment service."""
        try:
            return add_listing_file(
                actor=self.context['request'].user,
                listing_id=self.context['view'].kwargs['listing_id'],
                title=validated_data['title'],
                uploaded_file=validated_data['file'],
            )
        except Listing.DoesNotExist as error:
            raise Http404('Listing not found.') from error
        except DjangoValidationError as error:
            raise serializers.ValidationError(as_serializer_error(error)) from error
            # as_serializer_error() приводит ошибку проверки Django
            # к формату, который удобно вернуть через Django REST Framework.
            # Без нее можно, но потеряются названия полей:
            # все сообщения превратятся в общий список ошибок
