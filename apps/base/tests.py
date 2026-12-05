# API-тесты прав доступа, мягкого удаления и восстановления.
"""Test API ownership rules, soft deletion, restoration, and booking deadlines."""

from datetime import datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status
from apps.bookings.utils.variables import CANCELLATION_NOTICE
from apps.listings.models import Listing, ListingFile
from apps.listings.utils.choices import Types
from apps.reviews.models import Review
from apps.users.models import User


@pytest.fixture
def api_client():
    """Return an unauthenticated API client for the current test."""
    return APIClient()


@pytest.fixture
def api_data(db):
    # Подготовить владельца, арендатора, объявление и заявку.
    """Create users, a listing, and a request shared by deletion scenarios."""
    owner = User.objects.create_user(
        name="Owner",
        email="owner@example.com",
        password="TestPassword123!",
    )
    tenant = User.objects.create_user(
        name="Tenant",
        email="tenant@example.com",
        password="TestPassword123!",
    )
    listing = Listing.objects.create(
        user=owner,
        title="Test listing",
        property_type=Types.APARTMENT,
    )
    start_date = timezone.localdate() + timedelta(days=10)
    booking = Booking.objects.create(
        user=tenant,
        listing=listing,
        start_date=start_date,
        end_date=start_date + timedelta(days=3),
        total_price=150,
        status=Status.REJECTED,
    )

    return SimpleNamespace(
        owner=owner,
        tenant=tenant,
        listing=listing,
        booking=booking,
    )


@pytest.fixture(
    params=["listing", "booking", "file", "review"],
)
def resource(request, api_data, settings, tmp_path):
    # Подготовить объект и пользователя, имеющего право его удалить.
    """Create an owned test resource and its deletion and restoration URLs."""
    settings.MEDIA_ROOT = str(tmp_path)

    if request.param == "listing":
        obj = api_data.listing
        actor = api_data.owner
        stranger = api_data.tenant
        prefix = "listing"

    elif request.param == "booking":
        obj = api_data.booking
        actor = api_data.tenant
        stranger = api_data.owner
        prefix = "booking"

    elif request.param == "file":
        content = BytesIO()
        Image.new("RGB", (2, 2), "red").save(content, format="PNG")

        obj = ListingFile.objects.create(
            listing=api_data.listing,
            title="Test image",
            file=SimpleUploadedFile(
                "test.png",
                content.getvalue(),
                content_type="image/png",
            ),
        )
        actor = api_data.owner
        stranger = api_data.tenant
        prefix = "listing_file"

    else:
        api_data.booking.status = Status.COMPLETED
        api_data.booking.decided_at = timezone.now()
        api_data.booking.save(update_fields=["status", "decided_at"])

        obj = Review.objects.create(
            booking=api_data.booking,
            rating=5,
            comment="Test review.",
        )
        actor = api_data.tenant
        stranger = api_data.owner
        prefix = "review"

    return SimpleNamespace(
        obj=obj,
        actor=actor,
        stranger=stranger,
        delete_url=reverse(f"{prefix}_delete", kwargs={"pk": obj.pk}),
        restore_url=reverse(f"{prefix}_restore", kwargs={"pk": obj.pk}),
    )

def test_owner_can_soft_delete_and_restore(api_client, resource):
    """Verify that an owner can hide and restore each supported resource."""
    obj = resource.obj
    model = type(obj)
    api_client.force_authenticate(user=resource.actor)

    response = api_client.delete(resource.delete_url)

    assert response.status_code == 204
    assert model.all_objects.filter(pk=obj.pk).exists()
    assert not model.objects.filter(pk=obj.pk).exists()

    obj.refresh_from_db()
    assert obj.deleted_at is not None

    response = api_client.post(resource.restore_url)

    assert response.status_code == 200
    assert model.objects.filter(pk=obj.pk).exists()

    obj.refresh_from_db()
    assert obj.deleted_at is None

    # У объявления особый ответ: объект и предупреждения.
    data = (
        response.data["listing"]
        if isinstance(obj, Listing)
        else response.data
    )
    assert str(data["id"]) == str(obj.pk)

@pytest.mark.parametrize("operation", ["delete", "restore"])
def test_other_user_cannot_modify_resource(
    api_client,
    resource,
    operation,
):
    """Verify that another user receives HTTP 404 without changing the resource."""
    obj = resource.obj
    model = type(obj)

    if operation == "restore":
        obj.soft_delete(actor=resource.actor)

    before = model.all_objects.filter(pk=obj.pk).values().get()

    api_client.force_authenticate(user=resource.stranger)

    if operation == "delete":
        response = api_client.delete(resource.delete_url)
    else:
        response = api_client.post(resource.restore_url)

    assert response.status_code == 404

    after = model.all_objects.filter(pk=obj.pk).values().get()
    assert after == before


@pytest.mark.parametrize("operation", ["delete", "restore"])
def test_anonymous_user_cannot_modify_resource(
    api_client,
    resource,
    operation,
):
    """Verify that unauthenticated requests cannot delete or restore resources."""
    obj = resource.obj
    model = type(obj)

    if operation == "restore":
        obj.soft_delete(actor=resource.actor)

    before = model.all_objects.filter(pk=obj.pk).values().get()

    if operation == "delete":
        response = api_client.delete(resource.delete_url)
    else:
        response = api_client.post(resource.restore_url)

    assert response.status_code == 401

    after = model.all_objects.filter(pk=obj.pk).values().get()
    assert after == before


@pytest.mark.parametrize(
    ("offset", "expected_status"),
    [
        pytest.param(
            timedelta(microseconds=-1),
            204,
            id="before-cancellation-deadline",
        ),
        pytest.param(
            timedelta(0),
            400,
            id="exactly-at-cancellation-deadline",
        ),
        pytest.param(
            timedelta(microseconds=1),
            400,
            id="after-cancellation-deadline",
        ),
    ],
)
def test_confirmed_booking_deletion_deadline(
    api_client,
    api_data,
    offset,
    expected_status,
):
    """Verify deadline enforcement and cancellation when deleting a confirmed booking."""
    booking = api_data.booking
    booking.status = Status.CONFIRMED
    booking.save(update_fields=["status"])

    check_in = timezone.make_aware(
        datetime.combine(
            booking.start_date,
            api_data.listing.check_in_time,
        ),
        timezone.get_default_timezone(),
    )
    deadline = check_in - CANCELLATION_NOTICE

    api_client.force_authenticate(user=api_data.tenant)
    delete_url = reverse("booking_delete", kwargs={"pk": booking.pk})

    before = Booking.all_objects.filter(pk=booking.pk).values().get()

    with patch(
        "apps.base.services.deletion.timezone.now",
        return_value=deadline + offset,
    ):
        response = api_client.delete(delete_url)

    assert response.status_code == expected_status

    booking.refresh_from_db()

    if expected_status == 400:
        after = Booking.all_objects.filter(pk=booking.pk).values().get()
        assert after == before
        return

    assert booking.status == Status.CANCELLED
    assert booking.deleted_at is not None
    assert Booking.all_objects.filter(pk=booking.pk).exists()
    assert not Booking.objects.filter(pk=booking.pk).exists()

    restore_url = reverse("booking_restore", kwargs={"pk": booking.pk})
    response = api_client.post(restore_url)

    assert response.status_code == 200

    booking.refresh_from_db()
    assert booking.deleted_at is None
    assert booking.status == Status.CANCELLED
