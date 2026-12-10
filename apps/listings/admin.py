# Администрирование объявлений, вложений, адресов и городов.
"""Administer listings, attachments, and municipality records."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from django.forms import ModelForm
from django.http import HttpRequest, HttpResponse
from django.urls import URLPattern, URLResolver
from django.utils.safestring import SafeString

from django.contrib import admin
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect
from django.http import HttpResponseNotAllowed, JsonResponse
from django.urls import path, reverse
from django.utils.html import format_html

from .models import Listing, ListingFile, City, CityDistrict
from .forms import ListingAdminForm
from .utils.services import save_listing_file
from apps.base.admin import SoftDeleteAdminMixin
# Register your models here.
@admin.register(Listing)
class ListingAdmin(SoftDeleteAdminMixin):
    # Настройки просмотра и редактирования объявлений в админке.
    """Configure listing forms, search, filters, and location selection in Django admin."""

    form = ListingAdminForm
    list_display = (
        "title", "user", "city", "price_per_night", "status", "created_at",
    )
    list_select_related = ("user", "city", "city_district")
    search_fields = (
        "=id", "title", "description", "street", "house", "plz", "city__name",
        "user__name", "=user__id", "user__email",
    )
    list_filter = ("city__state", "status", "property_type", "created_at")
    autocomplete_fields = ("city", "user")
    ordering = ("-created_at", "pk")
    readonly_fields = ("id", "created_at", "updated_at")
    fieldsets = (
        ("General", {"fields": ("title", "user", "description", "property_type", "status")}),
        ("Address", {"fields": ("city", "city_district", "street", "house", "apartment", "plz")}),
        ("Stay conditions", {"fields": (
            "price_per_night", "rooms", "max_guests", "pets_allowed",
            "instant_booking_enabled", "owner_review_time", "check_in_time", "check_out_time",
        )}),
        ("Contact visibility", {"fields": ("show_phone", "show_email")}),
        ("Record details", {"fields": (
            "id", "created_at", "updated_at", "deleted_at", "restore_requires_superuser",
        ), "classes": ("collapse",)}),
    )

    def get_form(self, request: HttpRequest, obj: Listing | None = None, **kwargs: Any) -> type[ModelForm]:
        # Передать форме адрес загрузки районов выбранного города.
        """Pass the district lookup URL to the listing form's city widget."""
        form = super().get_form(request, obj, **kwargs)
        if "city" in form.base_fields:
            form.base_fields["city"].widget.attrs["data-districts-url"] = reverse(
                f"{self.admin_site.name}:listings_listing_districts",
            )
        return form

    def get_urls(self) -> list[URLPattern | URLResolver]:
        # Добавить защищённый адрес списка районов для формы админки.
        """Add an admin-protected endpoint for looking up city districts."""
        return [
            path("districts/", self.admin_site.admin_view(self.districts_view),
                 name="listings_listing_districts"),
            *super().get_urls(),
        ]

    def districts_view(self, request: HttpRequest) -> JsonResponse | HttpResponseNotAllowed:
        # Вернуть районы города сотруднику с доступом к объявлениям.
        """Return a city's districts to staff allowed to view or change listings."""
        if request.method != "GET":
            return HttpResponseNotAllowed(["GET"])
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        try:
            city_id = int(request.GET.get("city", ""))
        except (TypeError, ValueError):
            return JsonResponse({"detail": "Invalid city identifier."}, status=400)
        districts = CityDistrict.objects.filter(city_id=city_id).order_by("name", "pk")
        return JsonResponse({"results": list(districts.values("id", "name"))})

    class Media:
        # Подключить обновление районов при смене города.
        """Load the script that updates districts when the selected city changes."""

        js = ("listings/admin/city_districts.js",)


@admin.register(ListingFile)
class ListingFileAdmin(SoftDeleteAdminMixin):
    # Управление вложениями с проверкой лимита файлов объявления.
    """Manage listing attachments using the shared upload and deletion rules."""

    list_display = ("title", "listing_link", "created_at")
    list_display_links = ("title",)
    list_select_related = ("listing",)
    search_fields = (
        "title", "listing__title",
        "listing__user__name", "=listing__user__id", "listing__user__email",
    )
    ordering = ("title", "-created_at")

    readonly_fields = ("id", "created_at", "updated_at")
    fieldsets = (
        ("General", {"fields": ("title", "listing", "file")}),
        ("Record details", {"fields": (
            "id", "created_at", "updated_at", "deleted_at", "restore_requires_superuser",
        ), "classes": ("collapse",)}),
    )

    @admin.display(description="Listing", ordering="listing__title")
    def listing_link(self, obj: ListingFile) -> SafeString:
        # Открыть связанное объявление на отдельной странице админки.
        """Return a safe HTML link to the attachment's listing admin page."""
        url = reverse(f"{self.admin_site.name}:listings_listing_change", args=[obj.listing_id])
        return format_html('<a href="{}">{}</a>', url, obj.listing.title)

    def get_readonly_fields(
        self, request: HttpRequest, obj: ListingFile | None = None,
    ) -> Sequence[str | Callable[..., Any]]:
        # Защитить служебные поля, связь и содержимое существующего файла.
        """Protect metadata and prevent changing an existing attachment's listing or file."""
        fields = super().get_readonly_fields(request, obj)

        if obj is not None:
            return (*fields, "listing", "file")

        return fields

    def save_model(self, request: HttpRequest, obj: ListingFile, form: ModelForm, change: bool) -> None:
        # Сохранить вложение через общий сервис.
        """Save the attachment through the shared validation and locking service."""
        save_listing_file(attachment=obj)

    def changeform_view(
        self, request: HttpRequest, object_id: str | None = None,
        form_url: str = "", extra_context: dict[str, Any] | None = None,
    ) -> HttpResponse:
        # Показать сообщение, если сервис отклонил сохранение.
        """Show service validation errors as admin messages instead of an error page."""
        try:
            return super().changeform_view(
                request,
                object_id=object_id,
                form_url=form_url,
                extra_context=extra_context,
            )
        except ValidationError as error:
            self.message_user(
                request,
                " ".join(error.messages),
                level=messages.ERROR,
            )
            return redirect(request.path)


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    # Настройки поиска городов и фильтрации по федеральной земле.
    """Configure municipality search and federal-state filtering in Django admin."""

    list_per_page = 10
    list_display = ("id", "name", 'ags', 'state')
    list_select_related = ("state",)
    search_fields = ("name", 'state__name')
    list_filter = ("state",)
