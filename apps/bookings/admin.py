# Настройки административного списка бронирований.
"""Configure booking inspection and related-record links in Django admin."""

from __future__ import annotations

from django.http import HttpRequest
from django.utils.safestring import SafeString


from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import  Booking
from apps.base.admin import SoftDeleteAdminMixin

# Register your models here.

@admin.register(Booking)
class BookingAdmin(SoftDeleteAdminMixin):
    # Показывает даты, стоимость и статус бронирования в админке.
    """Display booking details while disabling standard admin creation and editing."""

    list_display = (
        "details_link", "listing_link", "tenant_link", "start_date", "end_date",
        "total_price", "status", "review_deadline",
    )
    list_display_links = None
    list_select_related = ("user", "listing")
    search_fields = (
        "=id", "listing__title",
        "user__name", "=user__id", "user__email",
        "listing__user__name", "=listing__user__id", "listing__user__email",
    )
    list_filter = ("start_date", "end_date", "status")
    ordering = ("-created_at", "pk")
    fieldsets = (
        ("General", {"fields": ("listing_link", "tenant_link", "status", "total_price")}),
        ("Stay", {"fields": ("start_date", "end_date", "adults", "children", "has_pets")}),
        ("Request", {"fields": (
            "description", "requires_owner_approval", "decision_reason", "decided_at", "review_deadline",
        )}),
        ("Contact visibility", {"fields": ("show_phone", "show_email")}),
        ("Record details", {"fields": (
            "id", "created_at", "updated_at", "deleted_at", "restore_requires_superuser",
        ), "classes": ("collapse",)}),
    )
    readonly_fields = ("listing_link", "tenant_link")

    @admin.display(description="Booking")
    def details_link(self, obj: Booking) -> SafeString:
        # Открыть подробности брони, не занимая таблицу полным UUID.
        """Return a safe HTML link to the booking's admin detail page."""
        url = reverse(f"{self.admin_site.name}:bookings_booking_change", args=[obj.pk])
        return format_html('<a href="{}">{}</a>', url, "Details")

    @admin.display(description="Listing", ordering="listing__title")
    def listing_link(self, obj: Booking) -> SafeString:
        # Вернуть ссылку на объявление бронирования.
        """Return a safe HTML link to the related listing."""
        url = reverse(f"{self.admin_site.name}:listings_listing_change", args=[obj.listing_id])
        return format_html('<a href="{}">{}</a>', url, obj.listing.title)

    @admin.display(description="Tenant", ordering="user__email")
    def tenant_link(self, obj: Booking) -> SafeString:
        # Вернуть ссылку на аккаунт арендатора.
        """Return a safe HTML link to the tenant's account."""
        url = reverse(f"{self.admin_site.name}:users_user_change", args=[obj.user_id])
        return format_html('<a href="{}">{}</a>', url, obj.user.email)

    # Метод has_add_permission Django вызывает, чтобы узнать,
    # разрешено ли добавление объектов через стандартную админку.
    def has_add_permission(self, request: HttpRequest) -> bool:
        # Запретить стандартное создание брони через админку.
        """Disable standard booking creation through Django admin."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Booking | None = None) -> bool:
        # Разрешать изменение брони только через сервисные операции.
        """Disable standard booking editing so changes use the booking services."""
        return False
