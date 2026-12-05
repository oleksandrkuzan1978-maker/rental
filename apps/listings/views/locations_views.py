# Публичные справочники земель, городов и районов.
"""Expose public federal-state, municipality, and district directories."""

from __future__ import annotations

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.filters import SearchFilter

from ..models import City, CityDistrict, State
from ..serializers import (
    CityDistrictSerializer,
    CitySerializer,
    StateSerializer,
)


class StateListView(ListAPIView):
    # Вернуть федеральные земли для выбора местоположения.
    """List federal states in alphabetical order."""

    serializer_class = StateSerializer
    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    queryset = State.objects.order_by("name", "pk")


class CityListView(ListAPIView):
    # Вернуть города выбранной федеральной земли.
    """List searchable municipalities within a selected federal state."""

    serializer_class = CitySerializer
    permission_classes = [AllowAny]
    filter_backends = [SearchFilter]
    search_fields = ["name"]

    def get_queryset(self) -> QuerySet[City]:
        # Проверить существование земли и выбрать её города.
        """Require the state to exist and return its municipalities in name order."""
        state = get_object_or_404(
            State,
            pk=self.kwargs["state_code"],
        )
        return state.cities.order_by("name", "pk")


class CityDistrictListView(ListAPIView):
    # Вернуть районы выбранного города.
    """List the districts belonging to a selected municipality."""

    serializer_class = CityDistrictSerializer
    permission_classes = [AllowAny]
    pagination_class = None
    filter_backends = []

    def get_queryset(self) -> QuerySet[CityDistrict]:
        # Проверить существование города и выбрать его районы.
        """Require the municipality to exist and return its districts in name order."""
        city = get_object_or_404(
            City,
            pk=self.kwargs["city_id"],
        )
        return city.districts.order_by("name", "pk")
