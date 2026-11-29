"""URL patterns for file urls."""

from django.urls import path

from ..views import (
    ListingFileCreateView,
    ListingFileDeleteView,
    ListingFileRestoreView,
    MyDeletedListingFileListView,
)

urlpatterns = [
    path('<uuid:listing_id>/files/', ListingFileCreateView.as_view(), name="listing_file_create",),
    path("files/<uuid:pk>/delete/", ListingFileDeleteView.as_view(), name="listing_file_delete",),
    path("files/<uuid:pk>/restore/", ListingFileRestoreView.as_view(), name="listing_file_restore",),
    path("<uuid:listing_id>/files/deleted/", MyDeletedListingFileListView.as_view()
                                                                            , name="my_deleted_listing_file_list",),
]
