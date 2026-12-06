# Юнит-тесты дат и интеграционные тесты сервисов бронирования.
"""Test booking dates, request processing, edits, prices, and owner-review deadlines."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import dates
from apps.bookings.services.creation import create_booking
from apps.bookings.services.updating import update_booking
from apps.bookings.services.exceptions import PriceConfirmationRequired
from apps.bookings.utils.choices import DecisionReason, Status
from apps.bookings.utils.variables import CANCELLATION_NOTICE
from apps.listings.models import City, Listing, State
from apps.listings.utils.choices import ListingStatus, Types
from apps.users.models import User


@pytest.fixture
def fixed_today(monkeypatch):
    # Зафиксировать текущую дату для воспроизводимости тестов.
    """Freeze the current date for repeatable booking-date checks."""
    today = date(2026, 1, 15)
    monkeypatch.setattr(dates.timezone, "localdate", lambda: today)
    return today


@pytest.mark.parametrize(
    ("start_date", "end_date"),
    [
        pytest.param(
            date(2026, 1, 14),
            date(2026, 1, 20),
            id="arrival-in-past",
        ),
        pytest.param(
            date(2026, 1, 20),
            date(2026, 1, 19),
            id="departure-before-arrival",
        ),
        pytest.param(
            date(2026, 1, 20),
            date(2026, 1, 20),
            id="departure-on-arrival",
        ),
        pytest.param(
            date(2026, 10, 16),
            date(2026, 10, 17),
            id="arrival-after-nine-months",
        ),
        pytest.param(
            date(2026, 1, 20),
            date(2026, 4, 21),
            id="stay-longer-than-three-months",
        ),
    ],
)
def test_invalid_booking_dates(fixed_today, start_date, end_date):
    # Отклонить даты, нарушающие правила бронирования.
    """Reject dates that violate arrival, departure, or stay-duration rules."""
    with pytest.raises(ValidationError):
        dates.validate_dates(start_date, end_date)


@pytest.mark.parametrize(
    ("start_date", "end_date"),
    [
        pytest.param(
            date(2026, 10, 15),
            date(2026, 10, 16),
            id="arrival-exactly-nine-months-ahead",
        ),
        pytest.param(
            date(2026, 1, 20),
            date(2026, 4, 20),
            id="stay-exactly-three-months",
        ),
    ],
)
def test_allowed_booking_dates(fixed_today, start_date, end_date):
    # Разрешить даты на допустимых границах.
    """Accept arrival and stay dates exactly on the supported limits."""
    dates.validate_dates(start_date, end_date)


@pytest.mark.parametrize(
    ("day", "months", "expected"),
    [
        pytest.param(
            date(2026, 1, 31),
            1,
            date(2026, 2, 28),
            id="february-in-regular-year",
        ),
        pytest.param(
            date(2028, 1, 31),
            1,
            date(2028, 2, 29),
            id="february-in-leap-year",
        ),
        pytest.param(
            date(2026, 12, 31),
            1,
            date(2027, 1, 31),
            id="next-year",
        ),
    ],
)
def test_add_calendar_months(day, months, expected):
    # Учесть длину месяца, високосный год и переход года.
    """Verify month-end clamping, leap years, and year changes."""
    assert dates._add_months(day, months) == expected


@pytest.fixture
def confirmed_booking_deadline():
    # Подготовить данные подтверждённой брони и границу отмены.
    """Build a confirmed booking and its cancellation deadline without database access."""
    listing = SimpleNamespace(check_in_time=time(14, 0))
    booking = SimpleNamespace(
        status=Status.CONFIRMED,
        start_date=date(2026, 6, 15),
    )

    check_in = timezone.make_aware(
        datetime.combine(booking.start_date, listing.check_in_time),
        timezone.get_default_timezone(),
    )
    deadline = check_in - CANCELLATION_NOTICE

    return listing, booking, deadline


def test_confirmed_change_before_deadline(confirmed_booking_deadline):
    # Разрешить изменение непосредственно перед границей.
    """Allow a confirmed booking change immediately before the deadline."""
    listing, booking, deadline = confirmed_booking_deadline

    dates.validate_confirmed_change_deadline(
        listing,
        booking,
        now=deadline - timedelta(microseconds=1),
    )


@pytest.mark.parametrize(
    "offset",
    [
        pytest.param(timedelta(0), id="exactly-at-deadline"),
        pytest.param(
            timedelta(microseconds=1),
            id="after-deadline",
        ),
    ],
)
def test_confirmed_change_at_or_after_deadline(
    confirmed_booking_deadline,
    offset,
):
    # Запретить изменение на границе и после неё.
    """Reject confirmed booking changes exactly at and after the deadline."""
    listing, booking, deadline = confirmed_booking_deadline

    with pytest.raises(ValidationError):
        dates.validate_confirmed_change_deadline(
            listing,
            booking,
            now=deadline + offset,
        )


@pytest.fixture
def booking_context(db):
    # Подготовить пользователей, опубликованное объявление и даты.
    """Create users, a published listing, and valid future booking dates."""
    owner = User.objects.create_user(
        name="Owner", email="owner@example.com", password="TestPassword123!",
    )
    tenant = User.objects.create_user(
        name="Tenant", email="tenant@example.com", password="TestPassword123!",
    )
    state = State.objects.create(code="11", name="Berlin")
    city = City.objects.create(ags="11000000", name="Berlin", state=state)
    listing = Listing(
        user=owner, title="Test apartment", property_type=Types.APARTMENT,
        status=ListingStatus.PUBLISHED, city=city, street="Teststraße",
        house="10", plz="10115", price_per_night=Decimal("50.00"),
        max_guests=3, pets_allowed=False, instant_booking_enabled=True,
    )
    listing.full_clean()
    listing.save()
    start_date = timezone.localdate() + timedelta(days=10)
    return SimpleNamespace(
        owner=owner, tenant=tenant, listing=listing,
        start_date=start_date, end_date=start_date + timedelta(days=3),
    )


@pytest.fixture
def make_booking(booking_context):
    # Создавать заявки через настоящий сервис проекта.
    """Return a factory that creates requests through the real booking service."""
    context = booking_context

    def create(**changes):
        """Create a booking using the fixture defaults and any supplied overrides."""
        data = {
            "user": context.tenant,
            "listing_id": context.listing.pk,
            "start_date": context.start_date,
            "end_date": context.end_date,
        }
        data.update(changes)
        return create_booking(**data)

    return create


def test_instant_booking_is_confirmed(make_booking):
    """Verify automatic confirmation, total price, and the absence of a review deadline."""
    booking = make_booking()
    booking.refresh_from_db()
    assert booking.status == Status.CONFIRMED
    assert booking.decision_reason == DecisionReason.AUTO_CONFIRMED
    assert booking.total_price == Decimal("150.00")
    assert booking.decided_at is not None
    assert booking.review_deadline is None


def test_booking_without_instant_confirmation_is_pending(booking_context, make_booking):
    """Verify that manual review creates a pending request with the listing's deadline."""
    listing = booking_context.listing
    listing.instant_booking_enabled = False
    listing.save(update_fields=["instant_booking_enabled"])
    before = timezone.now()
    booking = make_booking()
    after = timezone.now()
    booking.refresh_from_db()
    assert booking.status == Status.PENDING
    assert booking.decided_at is None
    timeout = listing.owner_review_time
    assert before + timeout <= booking.review_deadline <= after + timeout


def test_special_conditions_require_owner_decision(make_booking):
    """Require owner review for special conditions even when instant booking is enabled."""
    before = timezone.now()
    booking = make_booking(requires_owner_approval=True, description="Late arrival.")
    after = timezone.now()
    booking.refresh_from_db()
    assert booking.status == Status.PENDING
    timeout = booking.listing.owner_review_time
    assert before + timeout <= booking.review_deadline <= after + timeout


def test_special_conditions_without_description_are_rejected(make_booking):
    """Reject special conditions without an explanation and create no booking record."""
    before = Booking.all_objects.count()
    with pytest.raises(ValidationError) as error:
        make_booking(requires_owner_approval=True, description="   ")
    assert "description" in error.value.message_dict
    assert Booking.all_objects.count() == before


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        pytest.param({"adults": 3, "children": 1}, DecisionReason.CAPACITY_EXCEEDED, id="capacity-exceeded"),
        pytest.param({"has_pets": True}, DecisionReason.PETS_NOT_ALLOWED, id="pets-not-allowed"),
    ],
)
def test_booking_is_saved_as_rejected(make_booking, changes, reason):
    """Save a rejected request with the matching business-rule rejection reason."""
    booking = make_booking(**changes)
    booking.refresh_from_db()
    assert booking.status == Status.REJECTED
    assert booking.decision_reason == reason
    assert booking.decided_at is not None


def test_confirmed_booking_blocks_overlapping_dates(booking_context, make_booking):
    """Reject a request whose dates overlap another confirmed booking."""
    existing = make_booking()
    assert existing.status == Status.CONFIRMED
    booking = make_booking(
        start_date=booking_context.start_date + timedelta(days=1),
        end_date=booking_context.end_date + timedelta(days=1),
    )
    booking.refresh_from_db()
    assert booking.status == Status.REJECTED
    assert booking.decision_reason == DecisionReason.DATES_UNAVAILABLE


def test_arrival_on_previous_departure_date_is_allowed(make_booking):
    """Allow a stay to start on the previous booking's departure date."""
    existing = make_booking()
    booking = make_booking(
        start_date=existing.end_date,
        end_date=existing.end_date + timedelta(days=2),
    )
    booking.refresh_from_db()
    assert booking.status == Status.CONFIRMED


@pytest.mark.parametrize(
    "existing_status",
    [Status.DRAFT, Status.PENDING, Status.REJECTED, Status.CANCELLED, Status.COMPLETED],
)
def test_other_statuses_do_not_block_dates(make_booking, existing_status):
    """Verify that bookings without confirmed status do not occupy dates."""
    existing = make_booking(status=Status.DRAFT)
    # Подготовка состояния: проверяется занятость дат, а не переход статуса.
    Booking.all_objects.filter(pk=existing.pk).update(status=existing_status)
    booking = make_booking()
    booking.refresh_from_db()
    assert booking.status == Status.CONFIRMED


def test_invalid_confirmed_change_preserves_existing_booking(booking_context, make_booking):
    """Preserve a confirmed booking and notify its tenant when an edit fails validation."""
    booking = make_booking()
    previous = Booking.all_objects.filter(pk=booking.pk).values().get()
    with patch("apps.bookings.services.updating.send_booking_emails") as send_email:
        with pytest.raises(ValidationError):
            update_booking(
                user=booking_context.tenant, booking_id=booking.pk,
                changes={"adults": 4, "end_date": booking.end_date + timedelta(days=1)},
            )
        send_email.assert_called_once()
    current = Booking.all_objects.filter(pk=booking.pk).values().get()
    assert current == previous


def test_completed_booking_cannot_be_edited(booking_context, make_booking):
    """Reject edits to completed bookings without changing their stored data."""
    booking = make_booking(status=Status.DRAFT)
    Booking.all_objects.filter(pk=booking.pk).update(status=Status.COMPLETED)
    with pytest.raises(ValidationError):
        update_booking(
            user=booking_context.tenant, booking_id=booking.pk,
            changes={"description": "Changed."},
        )
    booking.refresh_from_db()
    assert booking.status == Status.COMPLETED
    assert booking.description == ""


def test_editing_draft_does_not_submit_it(booking_context, make_booking):
    """Keep an edited draft in draft status until it is explicitly submitted."""
    booking = make_booking(status=Status.DRAFT)
    update_booking(
        user=booking_context.tenant, booking_id=booking.pk,
        changes={"description": "Draft updated."},
    )
    booking.refresh_from_db()
    assert booking.status == Status.DRAFT
    assert booking.description == "Draft updated."
    assert booking.review_deadline is None


@pytest.mark.parametrize("initial_status", [Status.DRAFT, Status.CANCELLED])
@pytest.mark.parametrize("instant_booking", [True, False])
def test_resubmission_uses_normal_booking_rules(
    booking_context, make_booking, initial_status, instant_booking,
):
    """Process submitted drafts and cancelled requests using the usual booking rules."""
    listing = booking_context.listing
    listing.instant_booking_enabled = instant_booking
    listing.save(update_fields=["instant_booking_enabled"])
    booking = make_booking(status=Status.DRAFT)
    Booking.all_objects.filter(pk=booking.pk).update(status=initial_status)
    update_booking(
        user=booking_context.tenant, booking_id=booking.pk,
        changes={"status": Status.PENDING},
    )
    booking.refresh_from_db()
    expected = Status.CONFIRMED if instant_booking else Status.PENDING
    assert booking.status == expected
    assert booking.total_price == Decimal("150.00")
    if instant_booking:
        assert booking.review_deadline is None
    else:
        assert booking.review_deadline is not None


@pytest.mark.parametrize("accepted", [None, Decimal("199.00")])
def test_price_change_requires_exact_consent(booking_context, make_booking, accepted):
    # Без точного согласия сохранить прежнюю бронь и не отправлять отказ.
    """Preserve the old booking until the exact recalculated price is accepted."""
    booking = make_booking()
    before = Booking.all_objects.filter(pk=booking.pk).values().get()
    with patch("apps.bookings.services.updating.send_booking_emails") as notify:
        with pytest.raises(PriceConfirmationRequired) as error:
            update_booking(
                user=booking_context.tenant, booking_id=booking.pk,
                changes={"end_date": booking.end_date + timedelta(days=1)},
                accepted_total_price=accepted,
            )
    assert error.value.current_total_price == Decimal("150.00")
    assert error.value.proposed_total_price == Decimal("200.00")
    assert Booking.all_objects.filter(pk=booking.pk).values().get() == before
    notify.assert_not_called()


def test_price_consent_api_round_trip(booking_context, make_booking, settings):
    # API запрашивает согласие, проверяет свежую цену и сохраняет результат.
    """Verify the API price-consent flow, including a further change to the listing price."""
    from django.urls import reverse
    from rest_framework.test import APIClient

    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}
    booking = make_booking()
    client = APIClient()
    client.force_authenticate(booking_context.tenant)
    url = reverse("booking_update", kwargs={"pk": booking.pk})
    payload = {"end_date": str(booking.end_date + timedelta(days=1))}
    response = client.patch(url, payload, format="json")
    assert response.status_code == 400
    assert response.data["code"] == "price_confirmation_required"
    assert response.data["proposed_total_price"] == "200.00"
    booking.refresh_from_db()
    assert booking.total_price == Decimal("150.00")

    booking_context.listing.price_per_night = Decimal("60.00")
    booking_context.listing.save(update_fields=["price_per_night"])
    payload["accepted_total_price"] = "200.00"
    response = client.patch(url, payload, format="json")
    assert response.status_code == 400
    assert response.data["proposed_total_price"] == "240.00"

    payload["accepted_total_price"] = "240.00"
    response = client.patch(url, payload, format="json")
    assert response.status_code == 200
    assert response.data["total_price"] == "240.00"
    assert "accepted_total_price" not in response.data
    booking.refresh_from_db()
    assert booking.status == Status.CONFIRMED


def test_information_update_preserves_confirmed_price(booking_context, make_booking):
    # Комментарий и контакты не требуют согласия и не меняют цену.
    """Keep the confirmed price when only comments or contact flags change."""
    booking = make_booking()
    decided_at = booking.decided_at
    booking_context.listing.price_per_night = Decimal("90.00")
    booking_context.listing.save(update_fields=["price_per_night"])
    update_booking(
        user=booking_context.tenant, booking_id=booking.pk,
        changes={"description": "Updated comment", "show_phone": False},
    )
    booking.refresh_from_db()
    assert booking.total_price == Decimal("150.00")
    assert booking.decided_at == decided_at
    assert booking.description == "Updated comment"
    assert booking.show_phone is False


@pytest.mark.parametrize("timeout", [
    timedelta(minutes=1), timedelta(minutes=30),
    timedelta(hours=12), timedelta(hours=48),
])
def test_manual_review_uses_listing_timeout(booking_context, make_booking, timeout):
    # Использовать срок объявления, включая значения меньше часа.
    """Apply the listing's review duration, including values shorter than one hour."""
    listing = booking_context.listing
    listing.instant_booking_enabled = False
    listing.owner_review_time = timeout
    listing.save(update_fields=["instant_booking_enabled", "owner_review_time"])
    before = timezone.now()
    booking = make_booking()
    after = timezone.now()
    booking.refresh_from_db()
    assert booking.status == Status.PENDING
    assert before + timeout <= booking.review_deadline <= after + timeout


def test_pending_edit_preserves_deadline_after_listing_timeout_change(
    booking_context, make_booking,
):
    # Изменение настройки и заявки не продлевает действующее рассмотрение.
    """Keep an existing review deadline while applying the new setting to new requests."""
    listing = booking_context.listing
    listing.instant_booking_enabled = False
    listing.save(update_fields=["instant_booking_enabled"])
    booking = make_booking()
    deadline = booking.review_deadline
    listing.owner_review_time = timedelta(hours=12)
    listing.save(update_fields=["owner_review_time"])
    update_booking(
        user=booking_context.tenant, booking_id=booking.pk,
        changes={"description": "Updated pending request."},
    )
    booking.refresh_from_db()
    assert booking.status == Status.PENDING
    assert booking.review_deadline == deadline
    before = timezone.now()
    new_booking = make_booking()
    after = timezone.now()
    assert before + listing.owner_review_time <= new_booking.review_deadline <= after + listing.owner_review_time


def test_expired_request_edit_uses_current_listing_timeout(
    booking_context, make_booking,
):
    # Новое рассмотрение исправленной просроченной заявки использует свежий срок.
    """Use the latest listing duration when an edited expired request is reviewed again."""
    listing = booking_context.listing
    listing.instant_booking_enabled = False
    listing.save(update_fields=["instant_booking_enabled"])
    booking = make_booking()
    Booking.all_objects.filter(pk=booking.pk).update(
        review_deadline=timezone.now() - timedelta(seconds=1),
    )
    listing.owner_review_time = timedelta(minutes=15)
    listing.save(update_fields=["owner_review_time"])
    before = timezone.now()
    update_booking(
        user=booking_context.tenant, booking_id=booking.pk,
        changes={"description": "Resubmitted request."},
    )
    after = timezone.now()
    booking.refresh_from_db()
    assert booking.status == Status.PENDING
    assert before + listing.owner_review_time <= booking.review_deadline <= after + listing.owner_review_time


def test_custom_review_timeout_expires_at_deadline(booking_context, make_booking):
    # Существующая операция отклонения соблюдает установленный владельцем дедлайн.
    """Reject a request exactly when its configured review deadline is reached."""
    from apps.bookings.services.decisions import expire_booking

    listing = booking_context.listing
    listing.instant_booking_enabled = False
    listing.owner_review_time = timedelta(minutes=1)
    listing.save(update_fields=["instant_booking_enabled", "owner_review_time"])
    booking = make_booking()
    deadline = booking.review_deadline
    with patch("apps.bookings.services.decisions.timezone.now", return_value=deadline - timedelta(microseconds=1)):
        assert expire_booking(booking_id=booking.pk).status == Status.PENDING
    with patch("apps.bookings.services.decisions.timezone.now", return_value=deadline):
        result = expire_booking(booking_id=booking.pk)
    assert result.status == Status.REJECTED
    assert result.decision_reason == DecisionReason.REVIEW_TIMEOUT


@pytest.mark.parametrize("list_kind", ["incoming", "deleted"])
def test_inherited_booking_lists_do_not_apply_swagger_twice(
    booking_context, make_booking, list_kind,
):
    """Return scoped lists repeatedly without decorating an inherited GET twice."""
    from rest_framework.test import APIClient

    context = booking_context
    booking = make_booking(status=Status.DRAFT if list_kind == "deleted" else Status.PENDING)
    if list_kind == "deleted":
        booking.soft_delete(actor=context.tenant)
        actor, other = context.tenant, context.owner
        path = "/api/v1/bookings/mine/deleted/"
    else:
        # A tenant's draft must not appear in the owner's incoming list.
        make_booking(status=Status.DRAFT)
        actor, other = context.owner, context.tenant
        path = "/api/v1/bookings/incoming/"

    client = APIClient()
    client.force_authenticate(actor)
    for _ in range(2):
        response = client.get(path)
        assert response.status_code == 200
        assert [row["id"] for row in response.data["results"]] == [str(booking.pk)]

    client.force_authenticate(other)
    response = client.get(path)
    assert response.status_code == 200
    assert response.data["results"] == []
