# Маршруты главной страницы и административного сайта проекта.
"""Route the home page, admin site, API documentation, and versioned API endpoints."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework.permissions import AllowAny
from apps.base.index import index

schema_view = get_schema_view(
    openapi.Info(
        title="Rental API",
        default_version="v1",
        description=(
            "API for short-term property rentals. "
            "Provides user registration and authentication, "
            "listing search and management, file uploads, "
            "booking management, reviews and search statistics."
        ),
    ),
    public=True,
    permission_classes=[AllowAny],
)

urlpatterns = [
    path('', index, name='index'),
    path('admin/', admin.site.urls),

    path("swagger/", schema_view.with_ui("swagger", cache_timeout=0), name="schema-swagger-ui",),
    path("redoc/", schema_view.with_ui("redoc", cache_timeout=0), name="schema-redoc",),

    path('api/v1/auth/', include('apps.rental_auth.urls')),
    path('api/v1/users/', include('apps.users.urls')),
    path('api/v1/listings/', include('apps.listings.urls')),
    path('api/v1/bookings/', include('apps.bookings.urls')),
    path('api/v1/reviews/', include('apps.reviews.urls')),
    path('api/v1/analytics/', include('apps.analytics.urls')),
]


# Локальная выдача изображений; на сервере /media/ обслуживает Nginx.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
