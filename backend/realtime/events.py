from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction


def send_group_event(group_name, event_name, payload):
    """
    Sends a message to a Django Channels group.
    If inside a database transaction, defers execution until commit so uncommitted
    data is never published over WebSockets.
    """
    channel_layer = get_channel_layer()
    if not channel_layer:
        return

    message = {
        'type': 'broadcast_event',
        'data': {
            'event': event_name,
            'data': payload,
        },
    }

    def _send():
        try:
            async_to_sync(channel_layer.group_send)(group_name, message)
        except Exception:
            # Avoid breaking business operations if channel layer is temporarily unavailable
            pass

    transaction.on_commit(_send)


def broadcast_availability_updated(availability):
    """Broadcast updated faculty availability to all active subscribers."""
    from availability.serializers import FacultyAvailabilitySerializer

    data = FacultyAvailabilitySerializer(availability).data
    send_group_event('broadcast_availability', 'availability_updated', data)
    send_group_event('role_admin', 'availability_updated', data)


def broadcast_appointment_created(appointment):
    """Broadcast newly created appointment to the student, faculty, admins, and queue listeners."""
    from appointments.serializers import AppointmentSerializer

    data = AppointmentSerializer(appointment).data
    send_group_event(f'user_{appointment.student_id}', 'appointment_created', data)
    send_group_event(f'faculty_{appointment.faculty_id}', 'appointment_created', data)
    send_group_event('role_admin', 'appointment_created', data)


def broadcast_appointment_updated(appointment):
    """Broadcast appointment changes (e.g. status changes, reschedule, reason edit)."""
    from appointments.serializers import AppointmentSerializer

    data = AppointmentSerializer(appointment).data
    send_group_event(f'user_{appointment.student_id}', 'appointment_updated', data)
    send_group_event(f'faculty_{appointment.faculty_id}', 'appointment_updated', data)
    send_group_event('role_admin', 'appointment_updated', data)


def broadcast_appointment_deleted(appointment_id, faculty_id, student_id):
    """Broadcast appointment deletion/cancellation to student, faculty, and admins."""
    payload = {
        'id': appointment_id,
        'faculty': faculty_id,
        'student': student_id,
    }
    send_group_event(f'user_{student_id}', 'appointment_deleted', payload)
    send_group_event(f'faculty_{faculty_id}', 'appointment_deleted', payload)
    send_group_event('role_admin', 'appointment_deleted', payload)


def broadcast_queue_updated(faculty_id, queue_length, positions=None):
    """
    Broadcast the live queue count and each appointment's position.
    `positions` accepts a list of (student_id, info) pairs so one student with
    multiple appointments never has one position overwrite another.
    """
    queue_data = {
        'faculty_id': faculty_id,
        'queue_length': queue_length,
    }
    send_group_event(f'faculty_{faculty_id}', 'queue_updated', queue_data)
    send_group_event(f'faculty_queue_{faculty_id}', 'queue_updated', queue_data)
    send_group_event('role_admin', 'queue_updated', queue_data)

    if positions:
        entries = positions.items() if isinstance(positions, dict) else positions
        for student_id, info in entries:
            pos_data = {
                'faculty_id': faculty_id,
                'appointment_id': info.get('appointment_id'),
                'queue_position': info.get('queue_position'),
                'queue_length': queue_length,
                'estimated_wait_minutes': info.get('estimated_wait_minutes'),
                'estimated_wait_text': info.get('estimated_wait_text'),
            }
            send_group_event(f'user_{student_id}', 'my_queue_position_updated', pos_data)


def broadcast_turn_event(student_id, event_name, payload):
    """Personal queue event for one student (turn_approaching, turn_called)."""
    send_group_event(f'user_{student_id}', event_name, payload)


def broadcast_notification(notification):
    """Broadcast real-time persistent in-app notification to the recipient."""
    payload = {
        'id': notification.id,
        'category': notification.category,
        'title': notification.title,
        'message': notification.message,
        'is_read': notification.is_read,
        'appointment_id': notification.appointment_id,
        'created_at': notification.created_at.isoformat() if notification.created_at else None,
    }
    send_group_event(f'user_{notification.recipient_id}', 'notification_created', payload)


def broadcast_timetable_updated(faculty_ids, on_date, change_type="SCHEDULE_UPDATED"):
    """Notify connected clients that a date-effective or recurring timetable changed."""
    payload = {
        "faculty_ids": sorted({int(x) for x in faculty_ids if x is not None}),
        "date": on_date.isoformat() if hasattr(on_date, "isoformat") else str(on_date),
        "change_type": change_type,
    }
    send_group_event("broadcast_timetable", "timetable_updated", payload)
    for faculty_id in payload["faculty_ids"]:
        send_group_event(f"user_{faculty_id}", "timetable_updated", payload)
        send_group_event(f"faculty_{faculty_id}", "timetable_updated", payload)
    send_group_event("role_admin", "timetable_updated", payload)
