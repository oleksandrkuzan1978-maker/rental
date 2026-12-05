# Сериализаторы справочников местоположения.
"""Serialize federal states, municipalities, and city districts."""

from rest_framework import serializers

from ..models import City, CityDistrict, State


class StateSerializer(serializers.ModelSerializer):
    # Представить федеральную землю.
    """Expose a federal state's code and name."""

    class Meta:
        # Поля справочника земель.
        """Define the model and fields exposed by this serializer."""

        model = State
        fields = ("code", "name")


class CitySerializer(serializers.ModelSerializer):
    # Представить город и его федеральную землю.
    """Expose a municipality's identifier, name, AGS code, and state."""

    class Meta:
        # Поля справочника городов.
        """Define the model and fields exposed by this serializer."""

        model = City
        fields = ("id", "ags", "name", "state")


class CityDistrictSerializer(serializers.ModelSerializer):
    # Представить район города для выбора адреса.
    """Expose a district's identifier, name, code, and municipality."""

    class Meta:
        # Поля справочника районов.
        """Define the model and fields exposed by this serializer."""

        model = CityDistrict
        fields = ("id", "city", "code", "name")
        read_only_fields = ("id", "city", "code", "name")

