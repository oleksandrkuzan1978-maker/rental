"""Expose registration, JWT issuance and refresh, logout, and password changes."""

from __future__ import annotations

from django.utils.decorators import method_decorator
from drf_yasg.utils import no_body, swagger_auto_schema
from .serializers import RegistrationResponseSerializer, TokenPairResponseSerializer
from rest_framework import generics, status
from rest_framework.request import Request
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from rest_framework_simplejwt.views import  TokenObtainPairView, TokenRefreshView, TokenBlacklistView

from apps.rental_auth.serializers import (UserRegisterSerializer, UserSerializer
                                        , ChangePasswordSerializer, LoginSerializer, RefreshSerializer)
from .tokens import get_tokens_for_user, blacklist_all_tokens

# Create your views here.


@method_decorator(name="post", decorator=swagger_auto_schema(responses={200: "Refresh token revoked."}))
class LogoutView(TokenBlacklistView):
    """Blacklist the supplied refresh token and return HTTP 200."""


class AuthThrottleMixin:
    # Общий лимит запросов для представлений аутентификации.
    """Apply the shared authentication-request rate limit."""

    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

@method_decorator(name="post", decorator=swagger_auto_schema(responses={200: TokenPairResponseSerializer}))
class RefreshView(AuthThrottleMixin, TokenRefreshView):
    # Обновление JWT с проверкой доступности аккаунта.
    """Refresh JWTs while checking that the account remains available."""

    serializer_class = RefreshSerializer


@method_decorator(name="post", decorator=swagger_auto_schema(request_body=no_body, responses={204: "Refresh tokens revoked."}))
class LogoutAllView(APIView):
    # Представление для отзыва refresh-токенов текущего пользователя.
    """Revoke the current user's recorded refresh tokens."""

    def post(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Отозвать refresh-токены пользователя и вернуть HTTP 204.
        """Blacklist all recorded refresh tokens and return HTTP 204."""
        blacklist_all_tokens(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(name="post", decorator=swagger_auto_schema(responses={200: TokenPairResponseSerializer}))
class LoginView(AuthThrottleMixin, TokenObtainPairView):
    # Выдача JWT по email и паролю.
    """Issue JWTs after validating an email address and password."""

    serializer_class = LoginSerializer


@method_decorator(name="post", decorator=swagger_auto_schema(responses={201: RegistrationResponseSerializer}))
class RegisterView(AuthThrottleMixin, generics.CreateAPIView):
    # Представление для регистрации и выдачи токенов новому пользователю.
    """Create an account and return its profile and JWT pair."""

    serializer_class = UserRegisterSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Зарегистрировать пользователя и вернуть его профиль и пару JWT.
        """Validate registration, create the user, and return the profile and tokens."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return Response({'user': UserSerializer(user).data
                            , **get_tokens_for_user(user)}
                        , status=status.HTTP_201_CREATED)


@method_decorator(name="patch", decorator=swagger_auto_schema(request_body=ChangePasswordSerializer, responses={200: TokenPairResponseSerializer}))
class ChangePasswordView(APIView):
    # Представление для смены пароля текущего пользователя.
    """Change the current user's password and replace their refresh tokens."""

    def patch(self, request: Request, *args: object, **kwargs: object) -> Response:
        # Сменить пароль, отозвать старые refresh-токены и выдать новую пару JWT.
        """Save the new password, revoke recorded refresh tokens, and issue a new pair."""
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        blacklist_all_tokens(user)
        return Response(get_tokens_for_user(user), status=status.HTTP_200_OK)
