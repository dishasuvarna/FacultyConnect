from django.urls import path
from .views import RequestCollection, RequestDetail, SpeechToText
urlpatterns=[path("",RequestCollection.as_view()),path("<int:pk>/",RequestDetail.as_view()),path("transcribe/",SpeechToText.as_view())]
