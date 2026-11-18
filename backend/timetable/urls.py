from django.urls import path

from .views import (
    FacultyFreeSlotsView,
    FacultyTimetableView,
    MyTimetableDetailView,
    MyTimetableListCreateView,
)

urlpatterns = [
    path('me/', MyTimetableListCreateView.as_view(), name='timetable-me'),
    path('me/<int:pk>/', MyTimetableDetailView.as_view(), name='timetable-me-detail'),
    path('faculty/<int:faculty_id>/', FacultyTimetableView.as_view(), name='timetable-faculty'),
    path('faculty/<int:faculty_id>/free-slots/', FacultyFreeSlotsView.as_view(), name='timetable-free-slots'),
]
