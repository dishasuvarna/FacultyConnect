from django.urls import path
from .views import AcademicAssistantView
urlpatterns = [path("", AcademicAssistantView.as_view(), name="academic-assistant")]
