# Модели событий просмотра объявлений и поиска жилья.
"""Record listing views and accommodation search events."""

from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings

from apps.listings.models import Listing
from apps.base.managers import DeleteQuerySet
from apps.base.models import UUIDModel, ProtectedDeleteModel

class ListingView(UUIDModel, ProtectedDeleteModel):
    # Одно открытие страницы объявления.
    """Record a counted opening of a listing page."""

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="views", verbose_name=_('Listing'))
    created_at = models.DateTimeField(auto_now_add=True)

    objects = DeleteQuerySet.as_manager()

    class Meta:
        # Настройки таблицы и индекса по объявлению и времени просмотра.
        """Configure the model's database representation and display settings."""

        db_table = 'listing_views'
        indexes = [models.Index(fields=['listing', 'created_at'], name='listing_views_time_idx')]
        ordering = ['-created_at']
        verbose_name = _('Listing View')
        verbose_name_plural = _('Listing Views')

        ## Внутри обработчика после получения доступного посетителю объявления.
            # if request.method == "GET":
            #     ListingView.objects.create(listing=listing)

        # Как посчитать просмотры за период?
        # views_count = ListingView.objects.filter(
        #     listing=listing,
        #     created_at__gte=period_start,
        #     created_at__lt=period_end,
        # ).count()


class SearchHistory(UUIDModel, ProtectedDeleteModel):
    # Один поисковый запрос посетителя.
    """Record a search phrase and its optional authenticated user."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL
                             , on_delete=models.SET_NULL
                             , null=True, blank=True
                             , related_name="search_history", verbose_name=_('User'))
    query = models.CharField(max_length=255, verbose_name=_('Query'))
    created_at = models.DateTimeField(auto_now_add=True)

    objects = DeleteQuerySet.as_manager()

    class Meta:
        # Настройки таблицы и сортировки запросов по времени.
        """Configure the model's database representation and display settings."""

        db_table = 'search_history'
        ordering = ['-created_at']
        verbose_name = _('Search history entry')
        verbose_name_plural = _('Search history')
