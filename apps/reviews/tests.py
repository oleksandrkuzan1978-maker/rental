# Интеграционные тесты создания, редактирования и восстановления отзывов.
"""Test review ownership, completed-booking rules, ratings, and review-period limits."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.utils.choices import Status
from apps.listings.models import Listing
from apps.listings.utils.choices import Types
from apps.reviews import services, validators
from apps.reviews.models import Review
from apps.reviews.variables import REVIEW_CREATION_PERIOD
from apps.users.models import User


@pytest.fixture
def review_context(db):
    # Подготовить завершённую бронь с открытым сроком для отзыва.
    """Create a completed booking whose review period is still open."""
    owner = User.objects.create_user(
        name="Owner", email="owner@example.com", password="TestPassword123!",
    )
    tenant = User.objects.create_user(
        name="Tenant", email="tenant@example.com", password="TestPassword123!",
    )
    listing = Listing.objects.create(
        user=owner, title="Test listing", property_type=Types.APARTMENT,
    )
    now = timezone.now()
    end_date = timezone.localdate(now) - timedelta(days=1)
    # Подготовка состояния: переход в COMPLETED проверяется другими тестами.
    booking = Booking.objects.create(
        user=tenant, listing=listing,
        start_date=end_date - timedelta(days=3), end_date=end_date,
        total_price=150, status=Status.COMPLETED,
        decided_at=now - timedelta(hours=1),
    )
    return SimpleNamespace(owner=owner, tenant=tenant, booking=booking)


@pytest.mark.parametrize("rating", [1, 5])
def test_tenant_can_create_review_with_boundary_rating(review_context, rating):
    """Allow the booking tenant to create a review with either valid boundary rating."""
    context = review_context
    review = services.create_review(
        user=context.tenant, booking_id=context.booking.pk,
        rating=rating, comment="Test review.",
    )
    review.refresh_from_db()
    assert review.booking_id == context.booking.pk
    assert review.rating == rating
    assert review.comment == "Test review."
    assert Review.objects.filter(booking=context.booking).count() == 1


def test_other_user_cannot_create_review(review_context):
    """Prevent another user, including the listing owner, from reviewing the tenant's booking."""
    context = review_context
    # Даже владелец объявления не является автором заявки арендатора.
    with pytest.raises(PermissionDenied):
        services.create_review(
            user=context.owner, booking_id=context.booking.pk, rating=5,
        )
    assert not Review.all_objects.filter(booking=context.booking).exists()


@pytest.mark.parametrize(
    "status", [Status.DRAFT, Status.PENDING, Status.CONFIRMED, Status.REJECTED, Status.CANCELLED],
)
def test_only_completed_booking_can_be_reviewed(review_context, status):
    """Reject reviews for every booking status other than completed."""
    context = review_context
    Booking.all_objects.filter(pk=context.booking.pk).update(status=status)
    with pytest.raises(ValidationError):
        services.create_review(
            user=context.tenant, booking_id=context.booking.pk, rating=5,
        )
    assert not Review.all_objects.filter(booking=context.booking).exists()


def test_second_review_for_same_booking_is_rejected(review_context):
    """Reject a duplicate review without changing the original review."""
    context = review_context
    original = services.create_review(
        user=context.tenant, booking_id=context.booking.pk,
        rating=4, comment="Original review.",
    )
    before = Review.all_objects.filter(pk=original.pk).values().get()
    with pytest.raises(ValidationError):
        services.create_review(
            user=context.tenant, booking_id=context.booking.pk,
            rating=1, comment="Duplicate review.",
        )
    assert Review.all_objects.filter(booking=context.booking).count() == 1
    assert Review.all_objects.filter(pk=original.pk).values().get() == before


def test_tenant_can_update_review_within_allowed_period(review_context):
    """Allow the tenant to update a review while its review period is open."""
    context = review_context
    review = services.create_review(
        user=context.tenant, booking_id=context.booking.pk,
        rating=4, comment="Original review.",
    )
    services.update_review(
        user=context.tenant, review_id=review.pk,
        rating=5, comment="Updated review.",
    )
    review.refresh_from_db()
    assert review.rating == 5
    assert review.comment == "Updated review."
    assert review.booking_id == context.booking.pk


@pytest.mark.parametrize("operation", ["create", "update"])
@pytest.mark.parametrize("rating", [0, 6])
def test_rating_outside_allowed_range_is_rejected(review_context, operation, rating):
    """Reject ratings outside one to five during review creation and editing."""
    context = review_context
    if operation == "update":
        review = services.create_review(
            user=context.tenant, booking_id=context.booking.pk,
            rating=4, comment="Original review.",
        )
        before = Review.all_objects.filter(pk=review.pk).values().get()
    with pytest.raises(ValidationError) as error:
        if operation == "create":
            services.create_review(
                user=context.tenant, booking_id=context.booking.pk, rating=rating,
            )
        else:
            services.update_review(
                user=context.tenant, review_id=review.pk,
                rating=rating, comment="Forbidden change.",
            )
    assert "rating" in error.value.message_dict
    if operation == "create":
        assert not Review.all_objects.filter(booking=context.booking).exists()
    else:
        assert Review.all_objects.filter(pk=review.pk).values().get() == before


@pytest.mark.parametrize("operation", ["create", "update"])
@pytest.mark.parametrize(
    ("offset", "allowed"),
    [
        pytest.param(timedelta(microseconds=-1), True, id="before-deadline"),
        pytest.param(timedelta(0), True, id="exactly-at-deadline"),
        pytest.param(timedelta(microseconds=1), False, id="after-deadline"),
    ],
)
def test_review_period_boundary(review_context, monkeypatch, operation, offset, allowed):
    """Check review creation and editing immediately before, at, and after the deadline."""
    context = review_context
    if operation == "update":
        review = services.create_review(
            user=context.tenant, booking_id=context.booking.pk,
            rating=4, comment="Original review.",
        )
        before = Review.all_objects.filter(pk=review.pk).values().get()
    check_time = context.booking.decided_at + REVIEW_CREATION_PERIOD + offset
    monkeypatch.setattr(validators.timezone, "now", lambda: check_time)

    def perform():
        """Run the selected review-creation or review-update operation."""
        if operation == "create":
            return services.create_review(
                user=context.tenant, booking_id=context.booking.pk,
                rating=5, comment="Final review.",
            )
        return services.update_review(
            user=context.tenant, review_id=review.pk,
            rating=5, comment="Final review.",
        )

    if allowed:
        result = perform()
        result.refresh_from_db()
        assert result.rating == 5
        assert result.comment == "Final review."
        assert Review.objects.filter(booking=context.booking).count() == 1
    else:
        with pytest.raises(ValidationError):
            perform()
        if operation == "create":
            assert not Review.all_objects.filter(booking=context.booking).exists()
        else:
            assert Review.all_objects.filter(pk=review.pk).values().get() == before


@pytest.mark.parametrize("offset,allowed", [
    (timedelta(microseconds=-1), True),
    (timedelta(0), True),
    (timedelta(microseconds=1), False),
])
def test_restore_review_period_boundary(review_context, monkeypatch, offset, allowed):
    # Восстановление учитывает первоначальный срок, а не дату удаления.
    """Apply the original review deadline when restoring a deleted review."""
    context = review_context
    review = services.create_review(
        user=context.tenant, booking_id=context.booking.pk, rating=5,
    )
    review.soft_delete(actor=context.tenant)
    before = Review.all_objects.filter(pk=review.pk).values().get()
    check_time = context.booking.decided_at + REVIEW_CREATION_PERIOD + offset
    monkeypatch.setattr(validators.timezone, "now", lambda: check_time)

    if allowed:
        restored = review.restore(actor=context.tenant)
        assert restored.deleted_at is None
    else:
        with pytest.raises(ValidationError):
            review.restore(actor=context.tenant)
        assert Review.all_objects.filter(pk=review.pk).values().get() == before


def test_superuser_can_restore_expired_review(review_context, monkeypatch):
    # Суперпользователь восстанавливает отзыв после истечения срока.
    """Allow a superuser to restore an expired review that its author cannot restore."""
    context = review_context
    review = services.create_review(
        user=context.tenant, booking_id=context.booking.pk, rating=5,
    )
    admin = User.objects.create_superuser(
        name="Admin", email="admin@example.com", password="TestPassword123!",
    )
    review.soft_delete(actor=admin)
    check_time = context.booking.decided_at + REVIEW_CREATION_PERIOD + timedelta(days=1)
    monkeypatch.setattr(validators.timezone, "now", lambda: check_time)
    with pytest.raises(PermissionDenied):
        review.restore(actor=context.tenant)
    restored = review.restore(actor=admin)
    assert restored.deleted_at is None
    assert restored.restore_requires_superuser is False


def test_review_can_be_deleted_after_period(review_context, monkeypatch):
    # Истечение срока не запрещает автору удалить свой отзыв.
    """Allow authors to delete their reviews after the review period has ended."""
    context = review_context
    review = services.create_review(
        user=context.tenant, booking_id=context.booking.pk, rating=5,
    )
    check_time = context.booking.decided_at + REVIEW_CREATION_PERIOD + timedelta(days=1)
    monkeypatch.setattr(validators.timezone, "now", lambda: check_time)
    review.soft_delete(actor=context.tenant)
    review.refresh_from_db()
    assert review.deleted_at == check_time
