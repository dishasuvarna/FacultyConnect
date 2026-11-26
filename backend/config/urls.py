from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def api_root(request):
    return JsonResponse({
        'project': 'FacultyConnect - Real-Time Faculty Availability System',
        'version': '1.1.0',
        'endpoints': {
            'admin': '/admin/',
            'accounts': '/api/accounts/',
            'availability': '/api/availability/',
            'appointments': '/api/appointments/',
            'timetable': '/api/timetable/',
            'notifications': '/api/notifications/',
            'intelligent_requests': '/api/requests/',
            'academic_assistant': '/api/academic-assistant/',
            'websocket_events': '/ws/events/',
        },
    })


urlpatterns = [
    path('', api_root, name='api-root'),
    path('admin/', admin.site.urls),
    path('api/accounts/', include('accounts.urls')),
    path('api/availability/', include('availability.urls')),
    path('api/appointments/', include('appointments.urls')),
    path('api/timetable/', include('timetable.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/requests/', include('request_intelligence.urls')),
    path('api/academic-assistant/', include('academic_assistant.urls')),
]
