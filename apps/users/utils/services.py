# Мягкое удаление пользовательских аккаунтов.
"""Provide the service entry point for deleting the current user account."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.users.models import User

def soft_delete_user(*, user: User) -> tuple[int, dict[str, int]]:
    # Мягко удалить собственный аккаунт с проверкой обязательств.
    """Soft-delete the user's own account through the shared business checks."""
    return user.delete(actor=user)

