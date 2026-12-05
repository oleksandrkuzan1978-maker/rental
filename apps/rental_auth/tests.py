# API-тесты регистрации и входа по JWT.
"""Test registration, password hashing, and email-based JWT authentication."""

import pytest
from django.contrib.auth.hashers import identify_hasher
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.users.models import User


PASSWORD = "TestPassword123!"


@pytest.fixture
def auth_client(db, settings, request):
    # Изолировать кеш лимитов запросов от других тестов и приложения.
    """Return an API client with a rate-limit cache isolated to this test."""
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": request.node.nodeid,
        },
    }
    return APIClient()


@pytest.fixture
def registered_user(db):
    """Create a user with known credentials for authentication tests."""
    return User.objects.create_user(
        name="Test user", email="user@example.com", password=PASSWORD,
    )


def test_registration_without_phone_succeeds(auth_client):
    """Allow registration without a phone number."""
    response = auth_client.post(
        reverse("register"),
        {"name": "New user", "email": "new@example.com", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 201, response.data
    user = User.objects.get(pk=response.data["user"]["id"])
    assert user.phone == ""
    assert user.email == "new@example.com"
    assert response.data["access"]
    assert response.data["refresh"]


def test_registration_hashes_password_and_does_not_return_it(auth_client):
    """Store a password hash and omit the password from the registration response."""
    response = auth_client.post(
        reverse("register"),
        {"name": "New user", "email": "new@example.com", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 201, response.data
    user = User.objects.get(pk=response.data["user"]["id"])
    assert user.password != PASSWORD
    assert identify_hasher(user.password)
    assert user.check_password(PASSWORD)
    assert "password" not in response.data
    assert "password" not in response.data["user"]
    assert user.password not in response.content.decode()
    assert PASSWORD not in response.content.decode()


def test_registration_rejects_email_in_another_case(auth_client, registered_user):
    """Reject a registration email already used with different letter casing."""
    before = User.all_objects.count()
    response = auth_client.post(
        reverse("register"),
        {"name": "Duplicate", "email": "USER@EXAMPLE.COM", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 400, response.data
    assert "email" in response.data
    assert User.all_objects.count() == before


def test_login_accepts_email_in_another_case(auth_client, registered_user):
    """Issue JWTs when the login email uses different letter casing."""
    response = auth_client.post(
        reverse("login"),
        {"email": "USER@EXAMPLE.COM", "password": PASSWORD},
        format="json",
    )
    assert response.status_code == 200, response.data
    for token_class, key in [(AccessToken, "access"), (RefreshToken, "refresh")]:
        token = token_class(response.data[key])
        assert str(token[api_settings.USER_ID_CLAIM]) == str(registered_user.pk)
    # Проверить, что выданный access действительно открывает защищённый API.
    auth_client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    profile = auth_client.get(reverse("user_me"))
    assert profile.status_code == 200, profile.data
    assert str(profile.data["id"]) == str(registered_user.pk)


def test_wrong_password_does_not_issue_tokens(auth_client, registered_user):
    """Reject an incorrect password without issuing JWTs."""
    response = auth_client.post(
        reverse("login"),
        {"email": registered_user.email, "password": "WrongPassword123!"},
        format="json",
    )
    assert response.status_code == 401, response.data
    assert "access" not in response.data
    assert "refresh" not in response.data
