"""Search JWT records by user details while preserving SimpleJWT admin permissions."""

from django.contrib import admin

from rest_framework_simplejwt.token_blacklist.admin import (
    BlacklistedTokenAdmin,
    OutstandingTokenAdmin,
)
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)


admin.site.unregister(OutstandingToken)
admin.site.unregister(BlacklistedToken)


@admin.register(OutstandingToken)
class SearchableOutstandingTokenAdmin(OutstandingTokenAdmin):
    """Search issued tokens by user details or token identifier."""

    list_per_page = 10
    search_fields = ("user__name", "=user__id", "user__email", "jti")


@admin.register(BlacklistedToken)
class SearchableBlacklistedTokenAdmin(BlacklistedTokenAdmin):
    """Search revoked tokens by user details or token identifier."""

    list_per_page = 10
    search_fields = (
        "token__user__name", "=token__user__id", "token__user__email", "token__jti",
    )
