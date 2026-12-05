"""Test private review lists and the API contract needed by the frontend."""

from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import clear_url_caches
from django.utils import timezone
from PIL import Image
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.test import APIClient, APIRequestFactory

from apps.base.api_errors import api_exception_handler
from apps.bookings.models import Booking
from apps.bookings.serializers import BookingSerializer
from apps.bookings.services.capabilities import available_booking_actions
from apps.bookings.services.dates import cancellation_deadline
from apps.bookings.utils.choices import Status
from apps.listings.models import Listing
from apps.listings.utils.choices import ListingStatus, Types
from apps.reviews.models import Review
from apps.users.models import User


@pytest.fixture
def context(db):
    """Create unrelated participants and a completed booking with a review."""
    cache.clear()
    owner, tenant, other = [User.objects.create_user(name=name, email=f"{name}@example.com", password="TestPassword123!")
                            for name in ("owner", "tenant", "other")]
    listing = Listing.objects.create(user=owner, title="Private home", property_type=Types.APARTMENT)
    today = timezone.localdate()
    booking = Booking.objects.create(user=tenant, listing=listing,
        start_date=today - timedelta(days=4), end_date=today - timedelta(days=1),
        total_price=100, status=Status.COMPLETED, decided_at=timezone.now())
    review = Review.objects.create(booking=booking, rating=4, comment="A comfortable home.")
    return owner, tenant, other, listing, booking, review


@pytest.mark.parametrize("endpoint,actor", [("mine", 1), ("incoming", 0)])
def test_private_review_lists(context, endpoint, actor):
    """Expose related IDs only to the appropriate authenticated participant."""
    client = APIClient()
    client.force_authenticate(context[actor])
    response = client.get(f"/api/v1/reviews/{endpoint}/")
    assert response.status_code == 200
    rows = response.data["results"]
    assert len(rows) == 1
    assert str(rows[0]["booking_id"]) == str(context[4].pk)
    assert rows[0]["listing_title"] == context[3].title
    client.force_authenticate(context[2])
    assert client.get(f"/api/v1/reviews/{endpoint}/").data["count"] == 0
    Review.all_objects.filter(pk=context[5].pk).update(deleted_at=timezone.now())
    client.force_authenticate(context[actor])
    assert client.get(f"/api/v1/reviews/{endpoint}/").data["count"] == 0


@pytest.mark.parametrize("endpoint", ["mine", "incoming"])
def test_private_review_lists_require_login(context, endpoint):
    """Reject anonymous requests before returning private review data."""
    assert APIClient().get(f"/api/v1/reviews/{endpoint}/").status_code == 401


def test_public_reviews_do_not_expose_booking_ids(context):
    """Keep private identifiers out of the public review serializer."""
    from apps.reviews.serializers import ReviewSerializer
    assert "booking_id" not in ReviewSerializer(context[5]).data


def test_booking_metadata_includes_deleted_review(context):
    """Avoid offering a duplicate review after an existing review is hidden."""
    booking, review = context[4:]
    Review.all_objects.filter(pk=review.pk).update(deleted_at=timezone.now())
    booking = Booking.objects.select_related("listing", "user", "reviews").get(pk=booking.pk)
    request = APIRequestFactory().get("/")
    request.user = context[1]
    data = BookingSerializer(booking, context={"request": request}).data
    assert data["review_id"] == str(review.pk)
    assert data["review_deleted"] is True
    assert "create_review" not in data["available_actions"]
    assert "edit" not in data["available_actions"]
    assert "delete" in data["available_actions"]


def test_confirmed_actions_respect_exact_cancellation_boundary(context):
    """Hide tenant modification actions at the same cutoff enforced by services."""
    owner, tenant, _, listing, booking, _ = context
    booking.status = Status.CONFIRMED
    booking.start_date = timezone.localdate() + timedelta(days=5)
    deadline = cancellation_deadline(listing, booking)
    with patch("apps.bookings.services.capabilities.timezone.now", return_value=deadline - timedelta(microseconds=1)):
        assert {"edit", "delete", "cancel"} <= set(available_booking_actions(booking, tenant))
    with patch("apps.bookings.services.capabilities.timezone.now", return_value=deadline):
        assert available_booking_actions(booking, tenant) == []
        assert "cancel" in available_booking_actions(booking, owner)


def test_api_error_codes_preserve_retry_after():
    """Keep throttling status, details and retry headers while adding a code."""
    response = api_exception_handler(Throttled(wait=60), {})
    assert response.status_code == 429
    assert response["Retry-After"] == "60"
    assert response.data["error_codes"]["detail"] == "throttled"
    assert api_exception_handler(RuntimeError("unexpected"), {}) is None


def test_price_error_details_are_preserved():
    """Keep the price negotiation payload compatible with existing clients."""
    response = api_exception_handler(ValidationError({"code": "price_confirmation_required",
        "current_total_price": "100.00", "proposed_total_price": "150.00"}), {})
    assert response.status_code == 400
    assert response.data["code"] == "price_confirmation_required"
    assert response.data["proposed_total_price"] == "150.00"


def test_profile_phone_error_has_translation_code(context):
    """Expose a stable phone code without requiring English text matching."""
    client = APIClient()
    client.force_authenticate(context[1])
    response = client.patch("/api/v1/users/me/", {"phone": "+123"}, format="json")
    assert response.status_code == 400
    assert response.data["error_codes"]["phone"] == ["invalid_phone"]


def test_stats_can_be_requested_without_metric_ordering(context):
    """Return all statistics while retaining the default listing ordering."""
    Listing.objects.filter(pk=context[3].pk).update(status=ListingStatus.PUBLISHED)
    response = APIClient().get("/api/v1/listings/?include_stats=true")
    assert response.status_code == 200
    card = response.data["results"][0]
    assert card["reviews_count"] == 1
    assert card["views_count"] == 0
    assert card["average_rating"] == 4


def test_swagger_matches_actual_response_contract(context):
    """Document output statuses, private endpoints and restoration wrappers."""
    from config.urls import schema_view
    request = APIRequestFactory().get("/swagger/", HTTP_ACCEPT="application/json")
    response = schema_view.without_ui(cache_timeout=0)(request)
    assert response.status_code == 200
    schema = response.data
    assert "/reviews/mine/" in schema["paths"]
    assert "/reviews/incoming/" in schema["paths"]
    definitions = schema["definitions"]
    assert set(definitions["BookingResponse"]["properties"]["status"]["enum"]) == set(Status.values)
    assert "access" in definitions["RegistrationResponse"]["properties"]
    restore = schema["paths"]["/listings/{id}/restore/"]["post"]["responses"]
    assert "200" in restore and "201" not in restore


def test_local_media_is_served_only_in_debug(tmp_path, db):
    """Serve stored images locally and leave production delivery to Nginx."""
    import importlib
    import config.urls

    image = BytesIO()
    Image.new("RGB", (2, 2), "white").save(image, format="PNG")
    (tmp_path / "sample.png").write_bytes(image.getvalue())
    try:
        for debug, expected in [(True, 200), (False, 404)]:
            with override_settings(DEBUG=debug, MEDIA_ROOT=tmp_path):
                importlib.reload(config.urls)
                clear_url_caches()
                response = APIClient().get("/media/sample.png")
                assert response.status_code == expected
                if debug:
                    assert b"".join(response.streaming_content) == image.getvalue()
                response.close()
    finally:
        importlib.reload(config.urls)
        clear_url_caches()


def test_booking_list_metadata_has_no_per_row_queries(context, django_assert_num_queries):
    """Fetch pagination and all related metadata in two database queries."""
    client = APIClient()
    client.force_authenticate(context[1])
    with django_assert_num_queries(2):
        response = client.get("/api/v1/bookings/mine/")
        assert response.status_code == 200
        assert response.data["results"][0]["listing_title"] == context[3].title


def test_missing_api_object_has_not_found_code(context):
    """Normalize Django Http404 raised inside DRF without changing HTTP status."""
    from uuid import uuid4
    client = APIClient()
    client.force_authenticate(context[1])
    response = client.get(f"/api/v1/reviews/{uuid4()}/")
    assert response.status_code == 404
    assert response.data["error_codes"]["detail"] == "not_found"
