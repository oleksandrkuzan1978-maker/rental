"""Общие правила удаления через административную панель."""
from django.contrib import admin, messages
from django.core.exceptions import ValidationError, PermissionDenied

from .services.access import require_superuser
from .managers import DeleteQuerySet
from .models import ProtectedDeleteModel


class SuperuserDeleteAdminMixin(admin.ModelAdmin):
    """Разрешить физическое удаление только суперпользователю."""

    def has_delete_permission(self, request, obj=None):
        """Проверить право на удаление объекта."""
        return (
                request.user.is_active
                and request.user.is_superuser
        )

    def delete_model(self, request, obj: ProtectedDeleteModel):
        """Физически удалить один объект."""
        obj.full_delete(actor=request.user)

    def delete_queryset(self, request, queryset: DeleteQuerySet):
        """Физически удалить выбранные объекты."""
        queryset.full_delete(actor=request.user)


class SoftDeleteAdminMixin(SuperuserDeleteAdminMixin):
    """Добавить мягкое удаление и восстановление для суперпользователя."""

    actions = ("soft_delete_selected", "restore_selected")

    def get_readonly_fields(self, request, obj=None):
        """Запретить ручное изменение даты удаления."""
        fields = super().get_readonly_fields(request, obj)
        return tuple(dict.fromkeys((*fields, "deleted_at")))

    @admin.action(
        description="Soft delete selected records",
        permissions=["delete"],
    )
    def soft_delete_selected(self, request, queryset):
        """Мягко удалить выбранные неудалённые записи."""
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

        self.message_user(
            request,
            f"Soft-deleted records: {count}.",
            level=messages.INFO,
        )

    @admin.action(
        description="Restore selected records",
        permissions=["delete"],
    )
    def restore_selected(self, request, queryset):
        """Восстановить выбранные мягко удалённые записи."""
        require_superuser(request.user)
        count = 0

        for obj in queryset.filter(deleted_at__isnull=False).order_by("pk"):
            warnings = []

            try:
                obj.restore(actor=request.user, warnings=warnings)
            except (PermissionDenied, ValidationError) as error:
                self.message_user(
                    request,
                    f"{obj.pk}: {error}",
                    level=messages.ERROR,
                )
            else:
                count += 1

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