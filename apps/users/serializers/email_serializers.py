# Изменение email пользователя.
"""Validate password-protected changes to the current user's email address."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers


if TYPE_CHECKING:
    from apps.users.models import User as UserModel

User = get_user_model()


class ChangeEmailSerializer(serializers.Serializer):
    # Смена email текущего пользователя.
    """Change the user's email address after checking the current password."""

    email = serializers.EmailField(max_length=150)
    current_password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate_current_password(self, value: str) -> str:
        """Require the supplied password to match the current user's password."""
        user = self.context["request"].user

        if not user.check_password(value):
            raise serializers.ValidationError(
                _("Incorrect current password."), code="incorrect_password",
            )

        return value

    def validate_email(self, value: str) -> str:
        """Normalize the email address and require it to be unused by other accounts."""
        email = value.strip().lower()
        user = self.context["request"].user

        if User.all_objects.filter(
            email__iexact=email,
        ).exclude(pk=user.pk).exists():
            raise serializers.ValidationError(
                _("This email is already in use."), code="email_taken",
            )

        return email

    def update(
        self, instance: UserModel, validated_data: dict[str, str],
    ) -> UserModel:
        """Save only the new email address and report concurrent email conflicts."""
        email = validated_data["email"]

        try:
            with transaction.atomic():
                instance.email = email
                instance.save(update_fields=["email", "updated_at"])
        except IntegrityError as error:
            # Адрес мог занять другой запрос после проверки.
            email_taken = User.all_objects.filter(
                email__iexact=email,
            ).exclude(pk=instance.pk).exists()

            if email_taken:
                raise serializers.ValidationError({
                    "email": _("This email is already in use."),
                }, code="email_taken") from error

            raise

        return instance
