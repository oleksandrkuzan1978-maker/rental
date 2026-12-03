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


class DeletionStateFilter(admin.SimpleListFilter):
    """Отфильтровать записи по состоянию мягкого удаления."""
    title = "Deletion status"
    parameter_name = "deletion_status"

    def lookups(self, request, model_admin):
        """Предложить варианты состояния записи."""
        return (("active", "Not deleted"),
            ("deleted", "Deleted"),)

    def queryset(self, request, queryset):
        """Применить выбранное состояние удаления."""
        if self.value() == "active":
            return queryset.filter(deleted_at__isnull=True)

        if self.value() == "deleted":
            return queryset.filter(deleted_at__isnull=False)

        return queryset


class SoftDeleteAdminMixin(SuperuserDeleteAdminMixin):
    """Добавить мягкое удаление и восстановление для суперпользователя."""

    actions = ("soft_delete_selected", "restore_selected")

    def get_readonly_fields(self, request, obj=None):
        """Защитить служебные поля удаления от ручного изменения."""
        fields = super().get_readonly_fields(request, obj)
        return tuple(dict.fromkeys((
            *fields,
            "deleted_at",
            "restore_requires_superuser",
        )))

    def get_list_display(self, request):
        """Показать дату удаления в списке."""
        fields = super().get_list_display(request)
        return tuple(dict.fromkeys((*fields, "deleted_at")))

    def get_list_filter(self, request):
        """Добавить фильтр состояния удаления."""
        return (
            *super().get_list_filter(request),
            DeletionStateFilter,
        )

    def has_change_permission(self, request, obj=None):
        """Запретить стандартное редактирование удалённых записей."""
        if obj is not None and obj.deleted_at is not None:
            return False

        return super().has_change_permission(request, obj)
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
    def restore_selected(self, request, queryset):
        """Восстановить выбранные мягко удалённые записи."""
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