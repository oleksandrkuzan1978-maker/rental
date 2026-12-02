"""URL patterns for del rest urls."""

from django.urls import path

from ..views import (
    ListingDeleteView,
    ListingRestoreView,
    MyDeletedListingListView,
)

urlpatterns = [
    path('mine/deleted/', MyDeletedListingListView.as_view(), name='my_deleted_listing_list',),
    path("<uuid:pk>/delete/", ListingDeleteView.as_view(), name="listing_delete",),
    path('<uuid:pk>/restore/', ListingRestoreView.as_view(), name="listing_restore",),
]
