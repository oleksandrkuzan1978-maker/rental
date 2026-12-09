
"""Filter public and incoming reviews."""

from django_filters import rest_framework as filters

from apps.base.filters import CreatedAtDateRangeFilter
from .models import Review


class ReviewRatingFilter(filters.FilterSet):
    rating = filters.ChoiceFilter(
        choices=[(str(value), str(value)) for value in range(1, 6)],
    )

    class Meta:
        model = Review
        fields = ()


class PublicReviewFilter(ReviewRatingFilter):
    has_comment = filters.BooleanFilter(method="filter_has_comment")

    def filter_has_comment(self, queryset, name, value):
        if value:
            return queryset.exclude(comment="")
        return queryset.filter(comment="")


class IncomingReviewFilter(ReviewRatingFilter, CreatedAtDateRangeFilter):
    listing_id = filters.UUIDFilter(field_name="booking__listing_id")

    class Meta(CreatedAtDateRangeFilter.Meta):
        model = Review