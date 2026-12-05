"""Мягкое удаление пользовательских аккаунтов."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.users.models import User

def soft_delete_user(*, user: User) -> tuple[int, dict[str, int]]:
    """Мягко удалить собственный аккаунт с проверкой обязательств."""
    return user.delete(actor=user)

