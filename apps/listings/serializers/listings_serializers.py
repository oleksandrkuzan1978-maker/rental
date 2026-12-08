"""Serialize listing cards, full listing details, and deleted listing cards."""

from __future__ import annotations

from typing import Any

from django.db import IntegrityError, transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from django.utils.translation import gettext_lazy as _

from rest_framework import serializers

from ..models import Listing, ListingFile
from apps.base.serializers import ContactModelSerializer
from apps.base.services.access import lock_active_user
from .file_serializers import ListingFileSerializer

class ListingListSerializer(serializers.ModelSerializer):
    # Краткая карточка опубликованного объявления.
    """Expose a read-only listing card with its location, files, and available statistics."""

    city_name = serializers.CharField(
        source="city.name",
        read_only=True,
        default=None,
    )
    district_name = serializers.CharField(
        source="city_district.name",
        read_only=True,
        default=None,
    )
    files = ListingFileSerializer(many=True, read_only=True)

    average_rating = serializers.FloatField(
        read_only=True,
        allow_null=True,
        default=None,
    )

    views_count = serializers.IntegerField(
        read_only=True,
        allow_null=True,
        default=None,
    )

    reviews_count = serializers.IntegerField(
        read_only=True,
        allow_null=True,
        default=None,
    )

    class Meta:
        # Поля карточки, предназначенные для чтения.
        """Define the model and fields exposed by this serializer."""

        model = Listing
        fields = ("id", "title", "city", "city_name", "status",
                  "city_district", "district_name", "property_type", "price_per_night",
                  "rooms", "max_guests", "instant_booking_enabled", "owner_review_time", "files",
                  "average_rating", "views_count", "reviews_count",
        )
        read_only_fields = fields


class ListingSerializer(ContactModelSerializer):
    # Сериализатор объявлений со списком прикреплённых файлов.
    """Validate and save listings and expose their visible contact details and attachments."""

    files = serializers.SerializerMethodField()
    state_code = serializers.CharField(source="city.state_id", read_only=True, default=None,)
    state_name = serializers.CharField(source="city.state.name", read_only=True, default=None,)
    city_name = serializers.CharField(source="city.name", read_only=True, default=None,)
    district_name = serializers.CharField(source="city_district.name", read_only=True, default=None,)

    def get_files(self, obj: Listing) -> list[dict[str, Any]]:
        # Вернуть неудалённые вложения неудалённого объявления.
        """Return active attachments, or an empty list when the listing is deleted."""
        if obj.deleted_at is not None:
            return []

        return ListingFileSerializer(
            ListingFile.objects.filter(listing=obj),
            many=True,
            context=self.context,
        ).data

    class Meta:
        # Модель и поля объявления в API.
        """Define the model and fields exposed by this serializer."""

        model = Listing
        fields = ["id", "user", "title", "description", "property_type",
                  "price_per_night", "rooms", "state_code", "state_name", "city", "city_name",
                  "city_district", "district_name", "street",
                  "house", "apartment", "plz", "status", "files",
                  "show_phone", "show_email",
                  "contact_phone", "contact_email",
                  "max_guests", "pets_allowed", "instant_booking_enabled", "owner_review_time",
                  "check_in_time", "check_out_time",
                  ]
        read_only_fields = ["id", "user"]

    def create(self, validated_data: dict[str, Any]) -> Listing:
        """Validate and save a new listing through the shared saving method."""
        return self._save_listing(Listing(**validated_data))

    def update(self, instance: Listing, validated_data: dict[str, Any]) -> Listing:
        """Apply submitted fields to the latest locked version of the listing."""
        return self._save_listing(instance, validated_data)

    @transaction.atomic
    def _save_listing(
        self, listing_obj: Listing, changes: dict[str, Any] | None = None,
    ) -> Listing:
        # Проверить и сохранить актуальное состояние объявления.
        """Lock the active owner and current listing, then validate and save the changes."""
        owner = lock_active_user(user=listing_obj.user)

        if not listing_obj._state.adding:
            try:
                listing_obj = Listing.all_objects.select_for_update().get(pk=listing_obj.pk,)
            except Listing.DoesNotExist as error:
                raise Http404("Listing not found.") from error

            if listing_obj.deleted_at is not None:
                raise serializers.ValidationError(
                    _("A deleted listing cannot be edited.")
                )

        listing_obj.user = owner

        if changes is not None:
            for field, value in changes.items():
                setattr(listing_obj, field, value)

        try:
            listing_obj.full_clean()
            listing_obj.save()

        except DjangoValidationError as error:
            raise serializers.ValidationError(
                error.message_dict
            ) from error

        except IntegrityError as error:
            if "unique_address" not in str(error):
                raise

            raise serializers.ValidationError({
                "non_field_errors": _(
                    "An ad with this address already exists."
                ),
            }) from error

        return listing_obj


class DeletedListingListSerializer(ListingListSerializer):
    # Карточка удалённого объявления без вложений.
    """Expose a deleted listing card without attachment details."""

    class Meta(ListingListSerializer.Meta):
        """Define the model and fields exposed by this serializer."""

        fields = tuple(field for field in ListingListSerializer.Meta.fields if field !="files")
        read_only_fields = fields


class MissingFileWarningSerializer(serializers.Serializer):
    """Describe an attachment that could not be restored."""

    id = serializers.UUIDField(read_only=True)
    title = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)


class ListingRestoreResponseSerializer(serializers.Serializer):
    """Document the restored listing and warnings returned with HTTP 200."""

    listing = ListingSerializer(read_only=True)
    warnings = MissingFileWarningSerializer(many=True, read_only=True)
