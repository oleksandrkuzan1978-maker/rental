"""Expose authenticated profile retrieval, profile editing, and email changes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.generics import RetrieveUpdateAPIView, GenericAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from apps.users.serializers import ProfileUserSerializer, ChangeEmailSerializer

if TYPE_CHECKING:
    from apps.users.models import User

# Create your views here.

class CurrentUserView(RetrieveUpdateAPIView):
    # Получение профиля текущего пользователя.
    """Retrieve or partially update the authenticated user's own profile."""

    serializer_class = ProfileUserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self) -> User:
        """Return the authenticated user as the profile object."""
        return self.request.user

class ChangeEmailView(GenericAPIView):
    # Смена email авторизованного пользователя.
    """Change the authenticated user's email address after password validation."""

    serializer_class = ChangeEmailSerializer

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        """Validate and save the email change and return the updated address."""
        serializer = self.get_serializer(instance=request.user, data=request.data)
        serializer.is_valid(raise_exception=True)
        user=serializer.save()

        return Response({
            "message": "Email is changed.",
            "email": user.email,
        })
