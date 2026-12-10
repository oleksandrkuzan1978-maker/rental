# Общие правила удаления через административную панель.
"""Share permission-checked deletion and restoration actions in Django admin."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.db.models import Model, QuerySet
from django.http import HttpRequest

from .models import SoftDeleteModel

from django.contrib import admin, messages
from django.core.exceptions import ValidationError, PermissionDenied

from .services.access import require_superuser
from .managers import DeleteQuerySet
from .models import ProtectedDeleteModel


class SuperUserDeleteAdminMixin(admin.ModelAdmin):
    # Разрешить физическое удаление только суперпользователю.
    """Require a superuser for permanent deletion through Django admin."""

    list_per_page = 10

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        # Проверить право на удаление объекта.
        """Allow deletion only for an active superuser."""
        return (
                request.user.is_active
                and request.user.is_superuser
        )

    def delete_model(self, request: HttpRequest, obj: ProtectedDeleteModel) -> None:
        # Физически удалить один объект.
        """Permanently delete one record using the requesting user as actor."""
        obj.full_delete(actor=request.user)

    def delete_queryset(self, request: HttpRequest, queryset: DeleteQuerySet) -> None:
        # Физически удалить выбранные объекты.
        """Permanently delete selected records through the permission-checked queryset."""
        queryset.full_delete(actor=request.user)


class DeletionStateFilter(admin.SimpleListFilter):
    # Отфильтровать записи по состоянию мягкого удаления.
    """Filter admin rows by whether they have been soft-deleted."""

    title = "Deletion status"
    parameter_name = "deletion_status"

    def lookups(self, request: HttpRequest, model_admin: admin.ModelAdmin) -> tuple[tuple[str, str], ...]:
        # Предложить варианты состояния записи.
        """Return the active and deleted filter choices."""
        return (("active", "Not deleted"),
            ("deleted", "Deleted"),)

    def queryset(self, request: HttpRequest, queryset: QuerySet) -> QuerySet:
        # Применить выбранное состояние удаления.
        """Apply the selected deletion-state filter to the queryset."""
        if self.value() == "active":
            return queryset.filter(deleted_at__isnull=True)

        if self.value() == "deleted":
            return queryset.filter(deleted_at__isnull=False)

        return queryset


class SoftDeleteAdminMixin(SuperUserDeleteAdminMixin):
    # Добавить мягкое удаление и восстановление для суперпользователя.
    """Expose soft deletion and restoration actions with shared permission checks."""

    actions = ("soft_delete_selected", "restore_selected")

    def get_readonly_fields(self, request: HttpRequest, obj: SoftDeleteModel | None = None) -> tuple[str | Callable[..., Any], ...]:
        # Защитить служебные поля удаления от ручного изменения.
        """Keep deletion metadata read-only in admin forms."""
        fields = super().get_readonly_fields(request, obj)
        return tuple(dict.fromkeys((
            *fields,
            "deleted_at",
            "restore_requires_superuser",
        )))

    def get_list_display(self, request: HttpRequest) -> tuple[str | Callable[..., Any], ...]:
        # Показать дату удаления в списке.
        """Include the deletion timestamp in the admin list."""
        fields = super().get_list_display(request)
        return tuple(dict.fromkeys((*fields, "deleted_at")))

    def get_list_filter(
        self, request: HttpRequest,
    ) -> tuple[str | type[admin.ListFilter] | tuple[str, type[admin.FieldListFilter]], ...]:
        # Добавить фильтр состояния удаления.
        """Add the shared deletion-state filter to the admin list."""
        return (
            *super().get_list_filter(request),
            DeletionStateFilter,
        )

    def has_change_permission(self, request: HttpRequest, obj: SoftDeleteModel | None = None) -> bool:
        # Запретить стандартное редактирование удалённых записей.
        """Prevent ordinary admin editing of soft-deleted records."""
        if obj is not None and obj.deleted_at is not None:
            return False

        return super().has_change_permission(request, obj)
    def soft_delete_selected(self, request: HttpRequest, queryset: QuerySet[SoftDeleteModel]) -> None:
        # Мягко удалить выбранные неудалённые записи.
        """Soft-delete selected active records and report individual failures."""
        require_superuser(request.user)
        count = 0

        for obj in queryset.filter(deleted_at__isnull=True).order_by("pk"):
            try:
                deleted, _ = obj.soft_delete(actor=request.user)
            except (PermissionDenied, ValidationError) as error:
                self.message_user(
                    request,
                    f"{obj.pk}: {error}",
                    level=messages.ERROR,
                )
            else:
                count += deleted
                if deleted:
                    self.log_change(request, obj, "Soft-deleted through admin.")

        self.message_user(
            request,
            f"Soft-deleted records: {count}.",
            level=messages.INFO,
        )

    @admin.action(
        description="Restore selected records",
        permissions=["delete"],
    )
    def restore_selected(self, request: HttpRequest, queryset: QuerySet[SoftDeleteModel]) -> None:
        # Восстановить выбранные мягко удалённые записи.
        """Restore selected deleted records and report missing files and other failures."""
        require_superuser(request.user)
        count = 0

        for obj in queryset.filter(deleted_at__isnull=False).order_by("pk"):
            warnings = []

            try:
                obj = obj.restore(actor=request.user, warnings=warnings)
            except (PermissionDenied, ValidationError) as error:
                self.message_user(
                    request,
                    f"{obj.pk}: {error}",
                    level=messages.ERROR,
                )
            else:
                count += 1
                self.log_change(request, obj, "Restored through admin.")

                for attachment in warnings:
                    self.message_user(
                        request,
                        (
                            f"{attachment['title']} ({attachment['id']}): "
                            "The file is missing from storage and "
                            "could not be restored."
                        ),
                        level=messages.WARNING,
                    )

        self.message_user(
            request,
            f"Restored records: {count}.",
            level=messages.INFO,
        )
