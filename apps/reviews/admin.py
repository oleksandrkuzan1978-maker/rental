"""Настройки административного списка отзывов арендаторов."""

# from itertools import count
from django.contrib import admin
from .models import  Review
from apps.base.admin import SoftDeleteAdminMixin
# from django.contrib import messages
# from django.utils.formats import date_format
# from django.utils import timezone

# Register your models here.

@admin.register(Review)
class ReviewAdmin(SoftDeleteAdminMixin):
    """Настройки просмотра и поиска отзывов в админке."""

    list_display = ('id', 'rating', 'comment')
    list_select_related = ("booking__user", "booking__listing")
    search_fields = ('booking__user__email', "booking__listing__title", "rating")
    list_filter = ("rating", "booking__status",)
    ordering = ('-rating',)
    readonly_fields = ("booking", "rating", "comment")

    def has_add_permission(self, request):
        """Запретить создание отзывов через административную панель."""
        return False
