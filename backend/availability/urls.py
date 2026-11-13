from django.urls import path

from .views import (
    FacultyAvailabilityDetailView,
    FacultyAvailabilityListView,
    FacultyAvailabilityUpdateView,
)

urlpatterns = [
    path('', FacultyAvailabilityListView.as_view(), name='availability-list'),
    path('me/', FacultyAvailabilityUpdateView.as_view(), name='availability-manage'),
    path('<int:faculty_id>/', FacultyAvailabilityDetailView.as_view(), name='availability-detail'),
]
