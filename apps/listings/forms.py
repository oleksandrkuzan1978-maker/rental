"""Формы административной панели объявлений."""

from django import forms

from .models import CityDistrict, Listing


class ListingAdminForm(forms.ModelForm):
    """Ограничить районы городом, выбранным в форме объявления."""

    class Meta:
        """Использовать поля объявления и стандартную проверку модели."""

        model = Listing
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        """Подготовить районы для новой, существующей или отправленной формы."""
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
