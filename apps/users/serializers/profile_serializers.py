# Просмотр и изменение профиля пользователя.
"""Read user profiles and validate name and phone-number updates."""

from __future__ import annotations

from typing import TYPE_CHECKING

import phonenumbers

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.base.services.access import lock_active_user


if TYPE_CHECKING:
    from apps.users.models import User as UserModel

User = get_user_model()


class ProfileUserSerializer(serializers.ModelSerializer):
    # Просмотр профиля и изменение имени и телефона.
    """Expose the profile and allow changes to the user's name and phone number."""

    phone=serializers.CharField(required=False, allow_blank=True, max_length=100)
    phone_country=serializers.ChoiceField(choices=sorted(phonenumbers.SUPPORTED_REGIONS),
                                          required=False, write_only=True,)

    class Meta:
        """Define the model and fields exposed by this serializer."""

        model = User
        fields = ["id", "name", "email",
            "phone", "phone_country", "created_at", "updated_at",]
        read_only_fields = ["id", "email", "created_at", "updated_at",]

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        """Normalize a supplied phone number to E.164 using its country when needed."""
        attrs = super().validate(attrs)

        country = attrs.pop("phone_country", None)
        phone = attrs.get("phone")

        # Телефон не изменяется или пользователь удаляет его.
        if phone is None or phone == "":
            return attrs
        if not phone.startswith("+") and country is None:
            raise serializers.ValidationError({
                "phone_country": _(
                    "Select a country for the phone number, excluding the international code."
                ),
            }, code="phone_country_required")
        try:
            number = phonenumbers.parse(phone, country)
        except phonenumbers.NumberParseException:
            raise serializers.ValidationError({
                "phone": _("Could not recognize the number. Please check the number and the country.")
            }, code="invalid_phone") from None

        if not phonenumbers.is_valid_number(number):
            raise serializers.ValidationError({
                "phone": _("Phone number is not valid. Please check the phone number."),
            }, code="invalid_phone")
        attrs["phone"] = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164,)

        return attrs

    @transaction.atomic
    def update(
        self, instance: UserModel, validated_data: dict[str, str],
    ) -> UserModel:
        # Изменить профиль актуального активного пользователя.
        """Lock the active account and save only the submitted profile fields."""
        user = lock_active_user(user=instance)

        for field, value in validated_data.items():
            setattr(user, field, value)

        if validated_data:
            user.save(update_fields=[*validated_data, "updated_at"])

        return user
