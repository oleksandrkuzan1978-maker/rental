# API-тесты изменения профиля, телефона и email.
"""Test profile edits, phone normalization, and password-protected email changes."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.users.models import User


PASSWORD = "TestPassword123!"


@pytest.fixture
def profile_user(db):
    """Create a user with a known password and existing contact details."""
    return User.objects.create_user(
        name="Original name", email="user@example.com", password=PASSWORD,
        phone="+442083661177",
    )


@pytest.fixture
def profile_client(profile_user, settings, request):
    # Подготовить авторизованный клиент с отдельным кешем лимитов.
    """Return an authenticated API client with an isolated rate-limit cache."""
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": request.node.nodeid,
        },
    }
    client = APIClient()
    client.force_authenticate(user=profile_user)
    return client


def test_name_change_preserves_phone_and_email(profile_client, profile_user):
    """Change the user's name without overwriting their phone number or email address."""
    original_phone, original_email = profile_user.phone, profile_user.email
    response = profile_client.patch(
        reverse("user_me"), {"name": "Updated name"}, format="json",
    )
    assert response.status_code == 200, response.data
    profile_user.refresh_from_db()
    assert profile_user.name == "Updated name"
    assert profile_user.phone == original_phone
    assert profile_user.email == original_email


def test_national_phone_is_saved_in_international_format(profile_client, profile_user):
    """Normalize a national phone number using its selected country and save E.164 format."""
    response = profile_client.patch(
        reverse("user_me"),
        {"phone": "020 7946 0018", "phone_country": "GB"},
        format="json",
    )
    assert response.status_code == 200, response.data
    profile_user.refresh_from_db()
    assert profile_user.phone == "+442079460018"
    assert response.data["phone"] == "+442079460018"
    assert "phone_country" not in response.data


def test_invalid_phone_is_rejected_without_changes(profile_client, profile_user):
    """Reject an invalid phone number without changing the account."""
    before = User.all_objects.filter(pk=profile_user.pk).values().get()
    response = profile_client.patch(
        reverse("user_me"), {"phone": "123", "phone_country": "GB"}, format="json",
    )
    assert response.status_code == 400, response.data
    assert "phone" in response.data
    assert User.all_objects.filter(pk=profile_user.pk).values().get() == before


def test_phone_can_be_cleared(profile_client, profile_user):
    """Allow the user to clear their phone number with an empty string."""
    response = profile_client.patch(
        reverse("user_me"), {"phone": ""}, format="json",
    )
    assert response.status_code == 200, response.data
    profile_user.refresh_from_db()
    assert profile_user.phone == ""
    assert response.data["phone"] == ""


@pytest.mark.parametrize("current_password", [None, "WrongPassword123!"])
def test_email_change_requires_correct_password(
    profile_client, profile_user, current_password,
):
    """Reject an email change when the current password is absent or incorrect."""
    before = User.all_objects.filter(pk=profile_user.pk).values().get()
    data = {"email": "new@example.com"}
    if current_password is not None:
        data["current_password"] = current_password
    response = profile_client.post(reverse("change_email"), data, format="json")
    assert response.status_code == 400, response.data
    assert "current_password" in response.data
    assert User.all_objects.filter(pk=profile_user.pk).values().get() == before


def test_email_change_with_correct_password_succeeds(profile_client, profile_user):
    """Normalize and save a new email without changing other account data."""
    original_name, original_phone = profile_user.name, profile_user.phone
    response = profile_client.post(
        reverse("change_email"),
        {"email": "NEW@EXAMPLE.COM", "current_password": PASSWORD},
        format="json",
    )
    assert response.status_code == 200, response.data
    profile_user.refresh_from_db()
    assert profile_user.email == "new@example.com"
    assert response.data["email"] == "new@example.com"
    assert profile_user.name == original_name
    assert profile_user.phone == original_phone
    assert profile_user.check_password(PASSWORD)
    assert "current_password" not in response.data


def test_email_taken_in_another_case_is_rejected(profile_client, profile_user):
    """Reject an email already used by another account regardless of letter casing."""
    User.objects.create_user(name="Other", email="taken@example.com", password=PASSWORD)
    before = User.all_objects.filter(pk=profile_user.pk).values().get()
    response = profile_client.post(
        reverse("change_email"),
        {"email": "TAKEN@EXAMPLE.COM", "current_password": PASSWORD},
        format="json",
    )
    assert response.status_code == 400, response.data
    assert "email" in response.data
    assert User.all_objects.filter(pk=profile_user.pk).values().get() == before

def test_email_change_exposes_wrong_password_code(profile_client):
    """Return a stable code for an incorrect email-change confirmation password."""
    response = profile_client.post(reverse("change_email"), {
        "email": "new@example.com", "current_password": "WrongPassword123!",
    }, format="json")
    assert response.status_code == 400
    assert response.data["error_codes"]["current_password"] == ["incorrect_password"]


def test_email_change_exposes_taken_email_code(profile_client):
    """Identify a case-insensitive email conflict without matching English text."""
    User.objects.create_user(name="Other", email="taken@example.com", password=PASSWORD)
    response = profile_client.post(reverse("change_email"), {
        "email": "TAKEN@EXAMPLE.COM", "current_password": PASSWORD,
    }, format="json")
    assert response.status_code == 400
    assert response.data["error_codes"]["email"] == ["email_taken"]


def test_changed_email_becomes_the_login_address(profile_client, profile_user):
    """Accept the new email for login and reject the previous address."""
    old_email = profile_user.email
    response = profile_client.post(reverse("change_email"), {
        "email": "NEW@EXAMPLE.COM", "current_password": PASSWORD,
    }, format="json")
    assert response.status_code == 200
    assert response.data["email"] == "new@example.com"
    client = APIClient()
    assert client.post(reverse("login"), {"email": "new@example.com", "password": PASSWORD}, format="json").status_code == 200
    assert client.post(reverse("login"), {"email": old_email, "password": PASSWORD}, format="json").status_code == 401
