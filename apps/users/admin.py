# Формы и административные настройки пользовательских аккаунтов.
"""Configure account creation, profile forms, and permissions in Django admin."""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm
from django.db import transaction
from django.db.models import QuerySet

from .models import User
from apps.base.admin import SoftDeleteAdminMixin
from apps.base.services.access import require_superuser
from apps.rental_auth.tokens import blacklist_all_tokens


class UserAddForm(BaseUserCreationForm):
    # Форма создания пользователя с email и хешированием пароля.
    """Create email-based users with Django's password-hashing form."""

    class Meta:
        # Модель и поля формы создания пользователя.
        """Select the model and fields used by this form."""

        model = User
        fields = ("email", "name", "phone")


class UserEditForm(UserChangeForm):
    # Форма редактирования профиля и прав пользователя.
    """Edit account details and permissions using the custom user model."""

    class Meta(UserChangeForm.Meta):
        # Пользовательская модель для стандартной формы редактирования.
        """Select the model and fields used by this form."""

        model = User

    def clean(self) -> dict[str, Any]:
        # Проверить согласованность прав суперпользователя и доступа в админку.
        """Require staff access whenever superuser permission is enabled."""
        cleaned_data = super().clean()
        if cleaned_data.get("is_superuser") and not cleaned_data.get("is_staff"):
            self.add_error("is_staff", "A superuser must have staff access.")
        return cleaned_data


# Register your models here.
@admin.register(User)
class UserAdmin(SoftDeleteAdminMixin, BaseUserAdmin):
    # Админка аккаунтов с входом по email и формами смены пароля.
    """Configure profile and permission management for email-based user accounts."""

    add_form = UserAddForm
    form = UserEditForm
    filter_horizontal = ("groups", "user_permissions")
    actions = (*SoftDeleteAdminMixin.actions, "revoke_refresh_tokens")

    list_display = ("email", "name", 'phone', "is_active", "is_staff", "is_superuser", "created_at", "last_login")
    search_fields = ("name", "email", "=id", "phone")
    list_filter = ("is_active", "is_staff", "is_superuser")
    ordering = ("-created_at",)
    readonly_fields = ("last_login", "created_at", "updated_at", "deleted_at")

    # Форма редактирования существующего аккаунта
    fieldsets = (
        (None, {
            "fields": ("email", "password"),
        }),
        ("Профиль", {
            "fields": ("name", "phone"),
        }),
        ("Access", {
            "fields": (
                "is_active", "is_staff", "is_superuser", "groups", "user_permissions",
            ),
        }),
        ("Даты", {
            "fields": (
                "last_login",
                "created_at",
                "updated_at",
                "deleted_at",
                "restore_requires_superuser",
            ),
        }),
    )

    # Форма создания нового аккаунта
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "email",
                "name",
                "phone",
                "password1",
                "password2",
            ),
        }),
    )


    @admin.action(
        description="Revoke all refresh tokens for selected users",
        permissions=["change"],
    )
    def revoke_refresh_tokens(self, request: HttpRequest, queryset: QuerySet[User]) -> None:
        """Blacklist the selected accounts' refresh tokens and record the action."""
        require_superuser(request.user)

        count = 0
        for user in queryset.iterator():
            with transaction.atomic():
                blacklist_all_tokens(user)
                self.log_change(request, user, "Revoked all refresh tokens.")
            count += 1

        self.message_user(request, f"Accounts processed for refresh token revocation: {count}.")

    def has_add_permission(self, request: HttpRequest) -> bool:
        # Разрешить создание аккаунтов суперпользователям.
        """Allow superusers to create user accounts through Django admin."""
        return request.user.is_superuser

    def has_change_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        # Разрешить суперпользователю изменение неудалённых аккаунтов.
        """Allow superusers to edit accounts that are not soft-deleted."""
        return (
            request.user.is_superuser
            and super().has_change_permission(request, obj)
        )



