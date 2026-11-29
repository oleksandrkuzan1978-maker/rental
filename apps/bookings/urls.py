"""Маршруты API бронирований."""
from django.urls import path

from .views import (BookingCreateView,  BookingDecisionView, BookingDetailView, BookingUpdateView,
                    IncomingBookingListView, MyBookingListView, BookingCancelView, BookingCompleteView,)

urlpatterns = [
    path('', BookingCreateView.as_view(), name='booking_create'),
    path('<uuid:pk>/', BookingDetailView.as_view(), name='booking_detail'),
    path("<uuid:pk>/decision/", BookingDecisionView.as_view(), name='booking_decision'),
    path('<uuid:pk>/edit/', BookingUpdateView.as_view(), name='booking_update'),
    path('mine/', MyBookingListView.as_view(), name='my_booking_list'),
    path('incoming/', IncomingBookingListView.as_view(), name='incoming_booking_list'),
    path('<uuid:pk>/cancel/', BookingCancelView.as_view(), name='booking_cancel'),
    path('<uuid:pk>/complete/', BookingCompleteView.as_view(), name='booking_complete'),
]