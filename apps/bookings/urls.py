# Маршруты API бронирований.
"""Route booking creation, listing, decisions, edits, and lifecycle operations."""
from django.urls import path

from .views import (BookingCreateView,  BookingDecisionView, BookingDetailView, BookingUpdateView,
                    IncomingBookingListView, MyBookingListView, BookingCancelView, BookingCompleteView,
                    BookingDeleteView, BookingRestoreView, MyDeletedBookingListView)

urlpatterns = [
    path('', BookingCreateView.as_view(), name='booking_create'),
    path('<uuid:pk>/', BookingDetailView.as_view(), name='booking_detail'),
    path("<uuid:pk>/decision/", BookingDecisionView.as_view(), name='booking_decision'),
    path('<uuid:pk>/edit/', BookingUpdateView.as_view(), name='booking_update'),
    path('mine/', MyBookingListView.as_view(), name='my_booking_list'),
    path('incoming/', IncomingBookingListView.as_view(), name='incoming_booking_list'),
    path('<uuid:pk>/cancel/', BookingCancelView.as_view(), name='booking_cancel'),
    path('<uuid:pk>/complete/', BookingCompleteView.as_view(), name='booking_complete'),
    path('<uuid:pk>/delete/', BookingDeleteView.as_view(), name='booking_delete'),
    path('<uuid:pk>/restore/', BookingRestoreView.as_view(), name='booking_restore'),
    path('mine/deleted/', MyDeletedBookingListView.as_view(), name='my_deleted_booking_list'),

]