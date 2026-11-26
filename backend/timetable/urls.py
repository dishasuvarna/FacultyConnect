from django.urls import path

from .views import (
    FacultyFreeSlotsView,
    FacultyTimetableView,
    MyTimetableDetailView,
    MyTimetableListCreateView,
    SubstitutionCollectionView, SubstitutionDetailView, SubstitutionSuggestionsView,
    PeriodSwapCollectionView, PeriodSwapDetailView, PeriodSwapSuggestionsView,
)

urlpatterns = [
    path('substitutions/', SubstitutionCollectionView.as_view(), name='timetable-substitutions'),
    path('substitutions/suggestions/', SubstitutionSuggestionsView.as_view(), name='timetable-substitution-suggestions'),
    path('substitutions/<int:pk>/', SubstitutionDetailView.as_view(), name='timetable-substitution-detail'),
    path('period-swaps/', PeriodSwapCollectionView.as_view(), name='timetable-period-swaps'),
    path('period-swaps/suggestions/', PeriodSwapSuggestionsView.as_view(), name='timetable-period-swap-suggestions'),
    path('period-swaps/<int:pk>/', PeriodSwapDetailView.as_view(), name='timetable-period-swap-detail'),
    path('me/', MyTimetableListCreateView.as_view(), name='timetable-me'),
    path('me/<int:pk>/', MyTimetableDetailView.as_view(), name='timetable-me-detail'),
    path('faculty/<int:faculty_id>/', FacultyTimetableView.as_view(), name='timetable-faculty'),
    path('faculty/<int:faculty_id>/free-slots/', FacultyFreeSlotsView.as_view(), name='timetable-free-slots'),
]
