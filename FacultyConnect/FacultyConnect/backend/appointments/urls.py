from django.urls import path

from .views import (
    AnalyticsView,
    AppointmentDetailView,
    AppointmentListCreateView,
    CallNextView,
    CancelView,
    CheckInView,
    FeedbackView,
    QueueView,
    SkipView,
    SlotsView,
    TokenCheckInView,
)

urlpatterns = [
    path('', AppointmentListCreateView.as_view(), name='appointment-list-create'),
    path('slots/', SlotsView.as_view(), name='appointment-slots'),
    path('analytics/', AnalyticsView.as_view(), name='appointment-analytics'),
    path('check-in-token/', TokenCheckInView.as_view(), name='appointment-token-check-in'),
    path('queue/call-next/', CallNextView.as_view(), name='queue-call-next'),
    path('<int:pk>/check-in/', CheckInView.as_view(), name='appointment-check-in'),
    path('<int:pk>/cancel/', CancelView.as_view(), name='appointment-cancel'),
    path('<int:pk>/skip/', SkipView.as_view(), name='appointment-skip'),
    path('<int:pk>/feedback/', FeedbackView.as_view(), name='appointment-feedback'),
    path('queue/', QueueView.as_view(), name='queue-own'),
    path('queue/<int:faculty_id>/', QueueView.as_view(), name='queue-faculty'),
    path('<int:pk>/', AppointmentDetailView.as_view(), name='appointment-detail'),
]
