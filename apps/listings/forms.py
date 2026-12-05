# Формы административной панели объявлений.
"""Build listing admin forms with city-specific district choices."""

from __future__ import annotations

from typing import Any


from django import forms

from .models import CityDistrict, Listing


class ListingAdminForm(forms.ModelForm):
    # Ограничить районы городом, выбранным в форме объявления.
    """Limit district choices to the city selected in the listing form."""

    class Meta:
        # Использовать поля объявления и стандартную проверку модели.
        """Select the model and fields used by this form."""

        model = Listing
        fields = "__all__"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Подготовить районы для новой, существующей или отправленной формы.
        """Prepare district choices for a new, existing, or submitted listing form."""
        super().__init__(*args, **kwargs)
        if "city_district" not in self.fields:
            return

        city_id = (
            self.data.get(self.add_prefix("city"))
            if self.is_bound
            else self.instance.city_id
        )
        try:
            city_id = int(city_id)
        except (TypeError, ValueError):
            self.fields["city_district"].queryset = CityDistrict.objects.none()
        else:
            self.fields["city_district"].queryset = (
                CityDistrict.objects.filter(city_id=city_id).order_by("name", "pk")
            )
