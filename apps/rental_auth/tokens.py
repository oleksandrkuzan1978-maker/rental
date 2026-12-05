"""Issue JWT pairs and blacklist recorded refresh tokens."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

if TYPE_CHECKING:
    from apps.users.models import User


def get_tokens_for_user(user: User) -> dict[str, str]:
    # Создаёт пару JWT-токенов для пользователя.
    #
    # Args:
    #     user: Пользователь, для которого выпускаются токены.
    #
    # Returns:
    #     Словарь со строковыми значениями токена доступа (`access`)
    #     и токена обновления (`refresh`).
    """Issue an access token and a refresh token for the given user.

    Args:
        user: The account for which tokens are issued.

    Returns:
        A dictionary containing the access and refresh token strings.
    """
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }

def blacklist_all_tokens(user: User) -> None:
    # Добавляет все зарегистрированные токены обновления пользователя в чёрный список.
    #
    # Повторный вызов не создаёт дубликатов. Уже выданные токены доступа
    # остаются действительными до истечения срока действия.
    #
    # Args:
    #     user: Пользователь, чьи токены обновления нужно отозвать.
    """Blacklist every recorded refresh token belonging to the user.

    Repeated calls do not create duplicate blacklist entries. Already issued
    access tokens remain valid until their own expiry time.

    Args:
        user: The account whose recorded refresh tokens should be revoked.
    """
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
