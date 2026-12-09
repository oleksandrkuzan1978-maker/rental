"""Verify contact disclosure for listing and booking participants."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.serializers import BookingSerializer
from apps.bookings.tests import booking_context, make_booking
from apps.bookings.utils.choices import Status
from apps.listings.serializers.listings_serializers import ListingSerializer
from apps.users.models import User


@pytest.mark.parametrize(
    ("status", "days_from_check_in"),
    [
        *[pytest.param(status, 0, id=status) for status in Status.values],
        pytest.param(Status.CONFIRMED, -1, id="confirmed-before-check-in"),
        pytest.param(Status.CONFIRMED, 1, id="confirmed-after-check-in"),
    ],
)
@pytest.mark.parametrize("viewer", ["owner", "tenant", "other", "anonymous"])
def test_contacts_require_confirmed_participation(
    booking_context, make_booking, status, days_from_check_in, viewer, monkeypatch,
):
    """Allow counterparties to see contacts from check-in while confirmed."""
    context = booking_context
    booking = make_booking()
    Booking.all_objects.filter(pk=booking.pk).update(status=status)
    booking.refresh_from_db()
    today = booking.start_date + timedelta(days=days_from_check_in)
    monkeypatch.setattr(timezone, "localdate", lambda: today)
    context.owner.phone = "+493012345678"
    context.tenant.phone = "+493087654321"
    context.owner.save(update_fields=["phone"])
    context.tenant.save(update_fields=["phone"])
    # Explicitly enable both visibility flags for the access matrix.
    context.listing.show_phone = context.listing.show_email = True
    context.listing.save(update_fields=["show_phone", "show_email"])
    booking.show_phone = booking.show_email = True
    other = User.objects.create_user(name="Other", email="other@example.invalid", password="Test123!")
    user = {"owner": context.owner, "tenant": context.tenant,
            "other": other, "anonymous": AnonymousUser()}[viewer]
    serializer_context = {"request": SimpleNamespace(user=user)}

    listing_data = ListingSerializer(context.listing, context=serializer_context).data
    booking_data = BookingSerializer(booking, context=serializer_context).data
    counterpart_allowed = status == Status.CONFIRMED and days_from_check_in >= 0
    listing_allowed = viewer == "owner" or (viewer == "tenant" and counterpart_allowed)
    booking_allowed = viewer == "tenant" or (viewer == "owner" and counterpart_allowed)
    assert listing_data["contact_email"] == (context.owner.email if listing_allowed else "")
    assert listing_data["contact_phone"] == (context.owner.phone if listing_allowed else "")
    assert booking_data["contact_email"] == (context.tenant.email if booking_allowed else "")
    assert booking_data["contact_phone"] == (context.tenant.phone if booking_allowed else "")


def test_visibility_flags_and_deleted_booking(booking_context, make_booking):
    """Visibility flags and soft deletion still prevent disclosure."""
    context = booking_context
    booking = make_booking()
    context.listing.show_phone = context.listing.show_email = False
    context.listing.save(update_fields=["show_phone", "show_email"])
    booking.show_phone = booking.show_email = False
    request = SimpleNamespace(user=context.tenant)
    assert ListingSerializer(context.listing, context={"request": request}).data["contact_email"] == ""
    request.user = context.owner
    assert BookingSerializer(booking, context={"request": request}).data["contact_email"] == ""

    Booking.all_objects.filter(pk=booking.pk).update(deleted_at=timezone.now())
    context.listing.show_email = True
    request.user = context.tenant
    assert ListingSerializer(context.listing, context={"request": request}).data["contact_email"] == ""
    booking.refresh_from_db()
    booking.show_email = True
    request.user = context.owner
    assert BookingSerializer(booking, context={"request": request}).data["contact_email"] == ""


def test_contacts_hidden_without_request(booking_context, make_booking):
    """Serializing outside an authenticated request does not disclose contacts."""
    booking = make_booking()
    assert ListingSerializer(booking_context.listing).data["contact_email"] == ""
    assert BookingSerializer(booking).data["contact_email"] == ""
