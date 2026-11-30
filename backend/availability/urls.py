from django.urls import path

from .views import (
    FacultyAvailabilityDetailView,
    FacultyAvailabilityListView,
    FacultyAvailabilityUpdateView,
    NoDeviceWindowDetailView,
    NoDeviceWindowListCreateView,
    PresenceView,
)

urlpatterns = [
    path('', FacultyAvailabilityListView.as_view(), name='availability-list'),
    path('me/', FacultyAvailabilityUpdateView.as_view(), name='availability-manage'),
    path('me/presence/', PresenceView.as_view(), name='availability-presence'),
    path('no-device-windows/', NoDeviceWindowListCreateView.as_view(), name='no-device-windows'),
    path('no-device-windows/<int:pk>/', NoDeviceWindowDetailView.as_view(), name='no-device-window-detail'),
    path('<int:faculty_id>/', FacultyAvailabilityDetailView.as_view(), name='availability-detail'),
]
