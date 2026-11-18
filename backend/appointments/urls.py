from django.urls import path

from .views import AppointmentDetailView, AppointmentListCreateView, QueueView, SlotsView

urlpatterns = [
    path('', AppointmentListCreateView.as_view(), name='appointment-list-create'),
    path('slots/', SlotsView.as_view(), name='appointment-slots'),
    path('queue/', QueueView.as_view(), name='queue-own'),
    path('queue/<int:faculty_id>/', QueueView.as_view(), name='queue-faculty'),
    path('<int:pk>/', AppointmentDetailView.as_view(), name='appointment-detail'),
]
