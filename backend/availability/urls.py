from django.urls import path
from .views import AvailabilityListView, AvailabilityUpdateView

urlpatterns = [
    path('', AvailabilityListView.as_view(), name='availability-list'),
    path('update/', AvailabilityUpdateView.as_view(), name='availability-update'),
]