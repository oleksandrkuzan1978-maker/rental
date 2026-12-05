"""Route public reviews, review editing, deletion, and restoration."""

from django.urls import path
from apps.reviews.views import (MyReviewListView, IncomingReviewListView, ReviewCreateView, ReviewUpdateView,
                                ReviewDeleteView, ReviewRestoreView,
                                ReviewDetailView, MyDeletedReviewListView,)

urlpatterns = [
    path("mine/", MyReviewListView.as_view(), name="my_review_list"),
    path("incoming/", IncomingReviewListView.as_view(), name="incoming_review_list"),
    path('', ReviewCreateView.as_view(), name='review_create'),
    path('<uuid:pk>/edit/', ReviewUpdateView.as_view(), name='review_update'),
    path('<uuid:pk>/delete/', ReviewDeleteView.as_view(), name='review_delete'),
    path('<uuid:pk>/restore/', ReviewRestoreView.as_view(), name='review_restore'),
    path('mine/deleted/', MyDeletedReviewListView.as_view(), name='my_deleted_review_list'),
    path("<uuid:pk>/", ReviewDetailView.as_view(), name="review_detail",),

]