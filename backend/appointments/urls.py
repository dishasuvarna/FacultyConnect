from django.urls import path

from .views import (
    AppointmentDetailView,
    AppointmentListCreateView,
    CallNextView,
    CancelView,
    CheckInView,
    QueueView,
    SkipView,
    SlotsView,
)

urlpatterns = [
    path('', AppointmentListCreateView.as_view(), name='appointment-list-create'),
    path('slots/', SlotsView.as_view(), name='appointment-slots'),
    path('queue/call-next/', CallNextView.as_view(), name='queue-call-next'),
    path('<int:pk>/check-in/', CheckInView.as_view(), name='appointment-check-in'),
    path('<int:pk>/cancel/', CancelView.as_view(), name='appointment-cancel'),
    path('<int:pk>/skip/', SkipView.as_view(), name='appointment-skip'),
    path('queue/', QueueView.as_view(), name='queue-own'),
    path('queue/<int:faculty_id>/', QueueView.as_view(), name='queue-faculty'),
    path('<int:pk>/', AppointmentDetailView.as_view(), name='appointment-detail'),
]
