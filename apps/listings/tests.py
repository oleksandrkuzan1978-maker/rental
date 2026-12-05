# Проверки валидации объявлений и их создания и изменения через API.
"""Test listing validation, owner permissions, review durations, and file uploads."""

from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework.test import APIClient

from apps.listings.models import City, CityDistrict, Listing, ListingFile, State
from apps.listings.utils import services as file_services
from apps.listings.utils.variables import MAX_FILES_PER_LISTING, MAX_FILE_SIZE
from apps.listings.utils.choices import ListingStatus, Types
from apps.users.models import User


@pytest.fixture
def listing_context(db):
    # Подготовить пользователей и города для каждого теста.
    """Create users and location records for listing tests."""
    owner = User.objects.create_user(
        name="Owner", email="owner@example.com", password="TestPassword123!",
    )
    other = User.objects.create_user(
        name="Other", email="other@example.com", password="TestPassword123!",
    )
    state = State.objects.create(code="11", name="Berlin")
    city = City.objects.create(ags="11000000", name="Berlin", state=state)
    other_city = City.objects.create(
        ags="11000001", name="Other test city", state=state,
    )
    other_district = CityDistrict.objects.create(
        city=other_city, code="01", name="Other district",
    )
    return SimpleNamespace(
        owner=owner, other=other, city=city, other_district=other_district,
    )


@pytest.fixture
def listing(listing_context):
    # Подготовить корректное, ещё не сохранённое объявление.
    """Build an unsaved listing with valid address and stay information."""
    return Listing(
        user=listing_context.owner,
        title="Test apartment",
        description="Original description.",
        property_type=Types.APARTMENT,
        status=ListingStatus.DRAFT,
        city=listing_context.city,
        street="Teststraße",
        house="10",
        plz="10115",
        price_per_night=Decimal("50.00"),
        max_guests=3,
    )


@pytest.fixture
def owner_client(listing_context):
    """Return an API client authenticated as the listing owner."""
    client = APIClient()
    client.force_authenticate(user=listing_context.owner)
    return client


def test_draft_can_be_saved_without_publication_fields(listing):
    """Allow a draft to omit the fields required only for publication."""
    listing.city = None
    listing.street = ""
    listing.house = ""
    listing.price_per_night = None
    listing.max_guests = None
    listing.full_clean()
    listing.save()
    listing.refresh_from_db()
    assert listing.status == ListingStatus.DRAFT
    assert listing.city_id is None
    assert listing.price_per_night is None
    assert listing.max_guests is None


def test_complete_listing_can_be_published(listing):
    """Allow publication of a listing with all required information."""
    listing.status = ListingStatus.PUBLISHED
    listing.full_clean()
    listing.save()
    listing.refresh_from_db()
    assert listing.status == ListingStatus.PUBLISHED


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("city", None, id="missing-city"),
        pytest.param("street", "   ", id="blank-street"),
        pytest.param("house", "", id="missing-house"),
        pytest.param("price_per_night", None, id="missing-price"),
        pytest.param("max_guests", None, id="missing-capacity"),
    ],
)
def test_publication_requires_mandatory_fields(listing, field, value):
    """Reject publication when a required address, price, or capacity field is missing."""
    listing.status = ListingStatus.PUBLISHED
    setattr(listing, field, value)
    with pytest.raises(ValidationError) as error:
        listing.full_clean()
    assert field in error.value.message_dict
    assert not Listing.all_objects.filter(pk=listing.pk).exists()


def test_district_from_another_city_is_rejected(listing, listing_context):
    """Reject a district that does not belong to the selected city."""
    listing.city_district = listing_context.other_district
    with pytest.raises(ValidationError) as error:
        listing.full_clean()
    assert "city_district" in error.value.message_dict
    assert not Listing.all_objects.filter(pk=listing.pk).exists()


def test_creation_uses_authenticated_user_as_owner(owner_client, listing_context):
    """Ignore a submitted owner ID and assign the authenticated user instead."""
    response = owner_client.post(
        reverse("listing_create"),
        {
            "title": "New draft",
            "property_type": Types.APARTMENT,
            "user": str(listing_context.other.pk),
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    created = Listing.objects.get(pk=response.data["id"])
    assert created.user_id == listing_context.owner.pk
    assert created.status == ListingStatus.DRAFT


def test_partial_update_preserves_other_fields_and_owner(
    owner_client, listing, listing_context,
):
    """Change only submitted editable fields without replacing other values or ownership."""
    listing.full_clean()
    listing.save()
    before = Listing.all_objects.filter(pk=listing.pk).values().get()
    response = owner_client.patch(
        reverse("listing_update", kwargs={"pk": listing.pk}),
        {"title": "Updated title", "user": str(listing_context.other.pk)},
        format="json",
    )
    assert response.status_code == 200, response.data
    after = Listing.all_objects.filter(pk=listing.pk).values().get()
    assert after["title"] == "Updated title"
    assert after["user_id"] == listing_context.owner.pk
    # updated_at закономерно меняется при сохранении.
    for field, value in before.items():
        if field not in {"title", "updated_at"}:
            assert after[field] == value, field


def test_listing_review_timeout_defaults_to_half_an_hour(listing):
    # Значение по умолчанию меньше часа и сохраняется в базе данных.
    """Save and reload the default thirty-minute owner-review duration."""
    assert listing.owner_review_time == timedelta(minutes=30)
    listing.full_clean()
    listing.save()
    listing.refresh_from_db()
    assert listing.owner_review_time == timedelta(minutes=30)


@pytest.mark.parametrize("timeout", [
    timedelta(seconds=59), timedelta(hours=48, seconds=1),
])
def test_listing_review_timeout_is_validated(listing, timeout):
    # Проверка модели отклоняет продолжительность за границами диапазона.
    """Reject review durations outside the allowed range during model validation."""
    listing.owner_review_time = timeout
    with pytest.raises(ValidationError) as error:
        listing.full_clean()
    assert "owner_review_time" in error.value.message_dict


@pytest.mark.parametrize("timeout", [
    timedelta(seconds=59), timedelta(hours=48, seconds=1),
])
def test_database_rejects_invalid_review_timeout(listing, timeout):
    # Ограничение базы данных действует и при обходе full_clean().
    """Enforce the duration range when queryset updates bypass model validation."""
    listing.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        Listing.all_objects.filter(pk=listing.pk).update(owner_review_time=timeout)
    listing.refresh_from_db()
    assert listing.owner_review_time == timedelta(minutes=30)


def test_owner_can_set_review_timeout_on_creation(owner_client):
    """Accept and return a custom review duration when the owner creates a listing."""
    response = owner_client.post(
        reverse("listing_create"),
        {
            "title": "Draft with custom response time",
            "property_type": Types.APARTMENT,
            "owner_review_time": "00:15:00",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    created = Listing.objects.get(pk=response.data["id"])
    assert created.owner_review_time == timedelta(minutes=15)
    assert response.data["owner_review_time"] == "00:15:00"


@pytest.mark.parametrize("value", ["00:01:00", "00:30:00", "2 00:00:00"])
def test_owner_can_change_review_timeout(owner_client, listing, value):
    """Allow the owner to change the review duration, including boundary values."""
    from django.utils.dateparse import parse_duration

    listing.save()
    response = owner_client.patch(
        reverse("listing_update", kwargs={"pk": listing.pk}),
        {"owner_review_time": value}, format="json",
    )
    assert response.status_code == 200, response.data
    listing.refresh_from_db()
    assert listing.owner_review_time == parse_duration(value)


@pytest.mark.parametrize("value", [
    "00:00:00", "-00:01:00", "00:00:59", "2 00:00:01", "invalid", None,
])
def test_api_rejects_invalid_review_timeout(owner_client, listing, value):
    """Reject malformed, missing, or out-of-range review-duration values."""
    listing.save()
    response = owner_client.patch(
        reverse("listing_update", kwargs={"pk": listing.pk}),
        {"owner_review_time": value}, format="json",
    )
    assert response.status_code == 400, response.data
    assert "owner_review_time" in response.data
    listing.refresh_from_db()
    assert listing.owner_review_time == timedelta(minutes=30)


def test_other_user_cannot_change_review_timeout(listing, listing_context):
    """Return HTTP 404 when another user tries to change the listing's review duration."""
    listing.save()
    client = APIClient()
    client.force_authenticate(user=listing_context.other)
    response = client.patch(
        reverse("listing_update", kwargs={"pk": listing.pk}),
        {"owner_review_time": "12:00:00"}, format="json",
    )
    assert response.status_code == 404
    listing.refresh_from_db()
    assert listing.owner_review_time == timedelta(minutes=30)


def test_public_listing_list_includes_review_timeout(owner_client, listing):
    """Include the owner's review duration in the public listing card."""
    listing.status = ListingStatus.PUBLISHED
    listing.owner_review_time = timedelta(minutes=15)
    listing.full_clean()
    listing.save()
    response = owner_client.get(reverse("listing_list"))
    assert response.status_code == 200, response.data
    assert response.data["results"][0]["owner_review_time"] == "00:15:00"


@pytest.fixture
def image_upload():
    # Создавать новый загружаемый файл для каждого вызова.
    """Return a factory for small, valid PNG uploads."""
    def create():
        """Create a fresh in-memory PNG upload."""
        content = BytesIO()
        Image.new("RGB", (2, 2), "red").save(content, format="PNG")
        return SimpleUploadedFile(
            "test.png", content.getvalue(), content_type="image/png",
        )

    return create


@pytest.fixture(params=["api", "admin"])
def upload_attachment(request, listing, listing_context, settings, tmp_path):
    # Проверять оба сервиса с отдельным временным хранилищем.
    """Return an attachment-saving function for the API or admin service path."""
    settings.MEDIA_ROOT = str(tmp_path)
    listing.full_clean()
    listing.save()

    def upload(file):
        """Save the supplied file through the selected attachment service."""
        if request.param == "api":
            return file_services.add_listing_file(
                actor=listing_context.owner,
                listing_id=listing.pk,
                title="Test image",
                uploaded_file=file,
            )
        attachment = ListingFile(listing=listing, title="Test image", file=file)
        return file_services.save_listing_file(attachment=attachment)

    return upload


def test_valid_image_is_saved(upload_attachment, image_upload):
    """Save a valid image and preserve its stored file contents."""
    uploaded = image_upload()
    expected_content = uploaded.read()
    uploaded.seek(0)
    attachment = upload_attachment(uploaded)
    attachment.refresh_from_db()
    assert ListingFile.objects.filter(pk=attachment.pk).exists()
    assert attachment.file.storage.exists(attachment.file.name)
    with attachment.file.open("rb") as saved:
        assert saved.read() == expected_content


def test_attachment_limit_is_enforced(upload_attachment, image_upload, listing):
    """Reject an upload that would exceed the listing's attachment limit."""
    for _ in range(MAX_FILES_PER_LISTING):
        upload_attachment(image_upload())
    with pytest.raises(ValidationError) as error:
        upload_attachment(image_upload())
    assert error.value.code == "listing_file_limit"
    assert ListingFile.all_objects.filter(listing=listing).count() == MAX_FILES_PER_LISTING


def test_account_storage_quota_is_enforced(
    upload_attachment, image_upload, monkeypatch, listing,
):
    """Reject a further upload when the account storage quota has been used."""
    first_file = image_upload()
    monkeypatch.setattr(file_services, "MAX_ACCOUNT_STORAGE", first_file.size)
    upload_attachment(first_file)
    with pytest.raises(ValidationError):
        upload_attachment(image_upload())
    assert ListingFile.all_objects.filter(listing=listing).count() == 1


@pytest.mark.parametrize("invalid_kind", ["damaged", "oversized"])
def test_invalid_image_is_not_saved(
    upload_attachment, image_upload, invalid_kind, listing,
):
    """Reject damaged or oversized images without creating attachment records."""
    if invalid_kind == "damaged":
        uploaded = SimpleUploadedFile(
            "damaged.png", b"This is not an image.", content_type="image/png",
        )
    else:
        valid_image = image_upload()
        content = valid_image.read()
        content += b"\0" * (MAX_FILE_SIZE + 1 - len(content))
        uploaded = SimpleUploadedFile("oversized.png", content, content_type="image/png")
    with pytest.raises(ValidationError) as error:
        upload_attachment(uploaded)
    assert "file" in error.value.message_dict
    assert not ListingFile.all_objects.filter(listing=listing).exists()


def test_upload_to_another_users_listing_is_forbidden(
    listing, listing_context, image_upload, settings, tmp_path,
):
    """Prevent uploads to a listing owned by another user."""
    settings.MEDIA_ROOT = str(tmp_path)
    listing.full_clean()
    listing.save()
    with pytest.raises(PermissionDenied):
        file_services.add_listing_file(
            actor=listing_context.other,
            listing_id=listing.pk,
            title="Forbidden image",
            uploaded_file=image_upload(),
        )
    assert not ListingFile.all_objects.filter(listing=listing).exists()


def test_upload_to_deleted_listing_is_forbidden(
    upload_attachment, image_upload, listing, listing_context,
):
    """Prevent uploads to a soft-deleted listing."""
    listing.soft_delete(actor=listing_context.owner)
    with pytest.raises(ValidationError):
        upload_attachment(image_upload())
    assert not ListingFile.all_objects.filter(listing=listing).exists()


def test_renaming_attachment_preserves_file_without_quota_check(
    upload_attachment, image_upload, monkeypatch, tmp_path,
):
    """Rename an attachment without replacing its file or applying a new-upload quota check."""
    attachment = upload_attachment(image_upload())
    original_name = attachment.file.name
    with attachment.file.open("rb") as saved:
        original_content = saved.read()
    files_before = {
        path.relative_to(tmp_path)
        for path in tmp_path.rglob("*") if path.is_file()
    }
    quota_check = Mock(wraps=file_services._check_storage_quota)
    monkeypatch.setattr(file_services, "_check_storage_quota", quota_check)
    attachment.title = "Renamed image"
    file_services.save_listing_file(attachment=attachment)
    attachment.refresh_from_db()
    assert attachment.title == "Renamed image"
    assert attachment.file.name == original_name
    quota_check.assert_not_called()
    with attachment.file.open("rb") as saved:
        assert saved.read() == original_content
    files_after = {
        path.relative_to(tmp_path)
        for path in tmp_path.rglob("*") if path.is_file()
    }
    assert files_after == files_before
