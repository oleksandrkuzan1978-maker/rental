"""Validate registration, JWT login and refresh, and password changes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework import serializers
from rest_framework.serializers import as_serializer_error
from django.contrib.auth.password_validation import validate_password
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from django.contrib.auth import get_user_model
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from apps.users.models import User as UserModel

User = get_user_model()

EMAIL_TAKEN = _("Email already exists")

def email_exists(email: str) -> bool:
    # Проверить, занят ли email, без учёта регистра.
    """Return whether an account already uses the email address, ignoring case."""
    return User.all_objects.filter(email__iexact=email).exists()

class UserRegisterSerializer(serializers.ModelSerializer):
    # Сериализатор регистрации пользователя по имени, email и паролю.
    """Register a user with a name, email address, and password."""

    password = serializers.CharField(write_only=True, trim_whitespace=False,)
    class Meta:
        # Модель и поля формы регистрации.
        """Define the model and fields exposed by this serializer."""

        model = User
        fields  = ['id', 'name', 'email', 'password']
        read_only_fields = ('id',)

    def validate_email(self, email: str) -> str:
        # Привести email к нижнему регистру и проверить, что он свободен.
        """Normalize the email address and reject addresses already used by an account."""
        email = email.lower()
        if User.all_objects.filter(email__iexact=email).first():
            raise serializers.ValidationError(EMAIL_TAKEN, code="email_taken")
        return email

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        # Проверить пароль по правилам Django с учётом данных пользователя.
        """Apply Django password rules using the proposed user's profile details."""
        attrs_without_password = attrs.copy()
        attrs_without_password.pop('password')

        user = User(**attrs_without_password)
        password = attrs['password']

        try:
            validate_password(password, user)
        except DjangoValidationError as error:
            raise serializers.ValidationError({
                'password': as_serializer_error(error)['non_field_errors'],
            }) from error

        return attrs

    def create(self, validated_data: dict[str, str]) -> UserModel:
        # Создать пользователя и сообщить об ошибке, если email уже занят.
        """Create the user and translate a concurrent email conflict into an API error."""
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as e:
            # Другой запрос мог занять email после проверки.
            if email_exists(validated_data["email"]):
                raise serializers.ValidationError({'email': EMAIL_TAKEN}, code="email_taken") from e
            raise
    # def create(self, validated_data):
    #     return User.objects.create_user(**validated_data)


class LoginSerializer(TokenObtainPairSerializer):
    # Сериализатор логирования пользователя.
    """Validate email and password credentials for JWT login."""

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        """Strip and lowercase the email address before authenticating the credentials."""
        attrs["email"] = attrs["email"].strip().lower()
        return super().validate(attrs)


class UserSerializer(serializers.ModelSerializer):
    # Сериализатор профиля пользователя.
    """Expose a read-only user profile without password data."""

    class Meta:
        # Модель и поля профиля пользователя в API.
        """Define the model and fields exposed by this serializer."""

        model = User
        fields = ['id', 'name', 'email', 'phone', 'created_at', 'updated_at']
        read_only_fields = fields


class ChangePasswordSerializer(serializers.Serializer):
    # Сериализатор смены пароля для текущего пользователя.
    """Validate the current password and save a different, valid new password."""

    old_password = serializers.CharField(write_only=True, trim_whitespace=False,)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False,)

    def validate_new_password(self, new_password: str) -> str:
        # Проверить новый пароль по правилам Django и вернуть его.
        """Validate the new password against Django's rules for the current user."""
        validate_password(new_password, self.context['request'].user)
        return new_password

    def validate_old_password(self, old_password: str) -> str:
        # Проверить старый пароль по сохранённому паролю пользователя.
        """Require the supplied password to match the user's stored password hash."""
        user = self.context['request'].user
        if not user.check_password(old_password):
            raise serializers.ValidationError(_('The password is incorrect'), code="incorrect_password")
        return old_password

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        # Проверить, что новый пароль отличается от старого.
        """Require the new password to differ from the current password."""
        old_password = attrs.get('old_password')
        new_password = attrs.get('new_password')
        if old_password and new_password and new_password == old_password:
            raise serializers.ValidationError({
                'new_password': _('The new password must be different from the current password.'),
            }, code="password_unchanged")
        return attrs

    def save(self, **kwargs: object) -> UserModel:
        # Сохранить хеш нового пароля и вернуть текущего пользователя.
        """Save the new password hash and return the current user."""
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class RefreshSerializer(TokenRefreshSerializer):
    # Обновить JWT или вернуть отказ, если пользователь недоступен.
    """Refresh JWTs while treating a missing account as an authentication failure."""

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        # Преобразовать отсутствие пользователя в ошибку аутентификации.
        """Convert a missing token owner into the standard inactive-account error."""
        try:
            return super().validate(attrs)

        except User.DoesNotExist:
            raise AuthenticationFailed(
                self.error_messages["no_active_account"],
                code="no_active_account",
            ) from None






class RegistrationResponseSerializer(serializers.Serializer):
    """Document the profile and JWT pair returned after registration."""

    user = UserSerializer(read_only=True)
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)


class TokenPairResponseSerializer(serializers.Serializer):
    """Describe the access and refresh tokens returned by authentication."""

    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
