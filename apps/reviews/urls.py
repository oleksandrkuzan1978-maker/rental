from django.urls import path
from apps.reviews.views import (ReviewCreateView, ReviewUpdateView
                                , ReviewDeleteView, ReviewRestoreView, MyDeletedReviewListView,)

urlpatterns = [
    path('', ReviewCreateView.as_view(), name='review_create'),
    path('<uuid:pk>/edit/', ReviewUpdateView.as_view(), name='review_update'),
    path('<uuid:pk>/delete/', ReviewDeleteView.as_view(), name='review_delete'),
    path('<uuid:pk>/restore/', ReviewRestoreView.as_view(), name='review_restore'),
    path('mine/deleted/', MyDeletedReviewListView.as_view(), name='my_deleted_review_list'),
]