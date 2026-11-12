from django.urls import path
from .views import FacultyAvailabilityListView, FacultyAvailabilityUpdateView

urlpatterns = [
    path('', FacultyAvailabilityListView.as_view(), name='availability-list'),
    path(
        'me/',
        FacultyAvailabilityUpdateView.as_view(),
        name='availability-manage',
    ),
]