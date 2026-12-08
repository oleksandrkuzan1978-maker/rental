# Настройки административного списка отзывов арендаторов.
"""Configure review inspection and related-record links in Django admin."""

from __future__ import annotations

from django.http import HttpRequest
from django.utils.safestring import SafeString


# from itertools import count
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import  Review
from apps.base.admin import SoftDeleteAdminMixin
# from django.contrib import messages
# from django.utils.formats import date_format
# from django.utils import timezone

# Register your models here.

@admin.register(Review)
class ReviewAdmin(SoftDeleteAdminMixin):
    # Настройки просмотра и поиска отзывов в админке.
    """Display reviews and related records without standard admin creation or editing."""

    list_display = ("listing_link", "author_link", "rating", "created_at")
    list_display_links = ("rating",)
    list_select_related = ("booking__user", "booking__listing")
    search_fields = (
        "booking__user__name", "=booking__user__id", "booking__user__email",
        "booking__listing__title",
        "booking__listing__user__name", "=booking__listing__user__id",
        "booking__listing__user__email", "=rating",
    )
    list_filter = ("rating", "booking__status")
    ordering = ("-created_at", "pk")
    readonly_fields = ("listing_link", "author_link", "booking_link")
    fieldsets = (
        ("General", {"fields": ("listing_link", "author_link", "booking_link", "rating", "comment")}),
        ("Record details", {"fields": (
            "id", "created_at", "updated_at", "deleted_at", "restore_requires_superuser",
        ), "classes": ("collapse",)}),
    )

    @admin.display(description="Listing", ordering="booking__listing__title")
    def listing_link(self, obj: Review) -> SafeString:
        # Вернуть ссылку на объявление из бронирования.
        """Return a safe HTML link to the reviewed listing."""
        url = reverse(f"{self.admin_site.name}:listings_listing_change", args=[obj.booking.listing_id])
        return format_html('<a href="{}">{}</a>', url, obj.booking.listing.title)

    @admin.display(description="Author", ordering="booking__user__email")
    def author_link(self, obj: Review) -> SafeString:
        # Вернуть ссылку на аккаунт автора отзыва.
        """Return a safe HTML link to the review author's account."""
        url = reverse(f"{self.admin_site.name}:users_user_change", args=[obj.booking.user_id])
        return format_html('<a href="{}">{}</a>', url, obj.booking.user.email)

    @admin.display(description="Booking")
    def booking_link(self, obj: Review) -> SafeString:
        # Вернуть ссылку на бронирование отзыва.
        """Return a safe HTML link to the reviewed booking."""
        url = reverse(f"{self.admin_site.name}:bookings_booking_change", args=[obj.booking_id])
        return format_html('<a href="{}">{}</a>', url, obj.booking_id)

    def has_add_permission(self, request: HttpRequest) -> bool:
        # Запретить создание отзывов через административную панель.
        """Disable review creation through Django admin."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Review | None = None) -> bool:
        # Запретить стандартное редактирование отзыва.
        """Disable standard editing of reviews through Django admin."""
        return False
