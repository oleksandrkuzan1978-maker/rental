from datetime import date, datetime, time, timedelta

from django import forms
from django.utils import timezone
from django_filters import rest_framework as filters


class DateRangeFilterForm(forms.Form):
    def clean(self):
        cleaned_data = super().clean()
        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")

        if date_from is not None and date_to is not None and date_from > date_to:
            self.add_error("date_to", "The end date must not be before the start date.")

        return cleaned_data


class CreatedAtDateRangeFilter(filters.FilterSet):
    date_from = filters.DateFilter(method="filter_date_from")
    date_to = filters.DateFilter(method="filter_date_to")

    class Meta:
        form = DateRangeFilterForm
        fields = ()

    @staticmethod
    def _start_of_day(day):
        return timezone.make_aware(
            datetime.combine(day, time.min),
            timezone.get_default_timezone(),
        )

    def filter_date_from(self, queryset, name, value):
        return queryset.filter(created_at__gte=self._start_of_day(value))

    def filter_date_to(self, queryset, name, value):
        if value == date.max:
            return queryset

        next_day = value + timedelta(days=1)
        return queryset.filter(created_at__lt=self._start_of_day(next_day))