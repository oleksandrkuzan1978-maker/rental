# Общие проверки прав и блокировка активного пользователя.
"""Check account permissions and lock active user records."""

from __future__ import annotations

from typing import TYPE_CHECKING


from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy as _

from apps.users.models import User

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser



def require_superuser(actor: User | AnonymousUser | None) -> None:
    # Проверить актуальные права на физическое удаление.
    """Require an active, undeleted superuser based on current database permissions."""
    if (
        actor is None
        or not actor.is_authenticated
        or not User.all_objects.filter(
            pk=actor.pk,
            is_active=True,
            is_superuser=True,
            deleted_at__isnull=True,
        ).exists()
    ):
        raise PermissionDenied(
            _("Only a superuser can permanently delete records.")
        )


def lock_active_user(*, user: User | AnonymousUser | None) -> User:
    # Заблокировать аккаунт внутри транзакции и проверить его доступ.
    """Lock and return an active account inside the caller's transaction.

    Args:
        user: The requesting account, or an unauthenticated value.

    Returns:
        The current, undeleted user record with a database row lock.

    Raises:
        PermissionDenied: The request has no authenticated, available account.
    """
    if user is None or not user.is_authenticated:
        raise PermissionDenied(_("You must be logged in."))

    try:
        return User.all_objects.select_for_update().get(
            pk=user.pk,
            is_active=True,
            deleted_at__isnull=True,
        )
    except User.DoesNotExist:
        raise PermissionDenied(_("The account is unavailable.")) from None


