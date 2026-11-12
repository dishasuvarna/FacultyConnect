from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/accounts/', include('accounts.urls')),
    path('api/availability/', include('availability.urls')),
    path('api/appointments/', include('appointments.urls')),
]