import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from realtime.events import broadcast_notification
from .models import Notification, NotificationPreference

logger = logging.getLogger(__name__)


def _send_email_task_with_retry(recipient_email, subject, body, max_retries=3):
    """Background email worker with retry mechanism."""
    for attempt in range(1, max_retries + 1):
        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@facultyconnect.edu'),
                recipient_list=[recipient_email],
                fail_silently=False,
            )
            logger.info(f'Email delivered to {recipient_email} on attempt {attempt}')
            return True
        except Exception as e:
            logger.warning(f'Email delivery attempt {attempt} failed for {recipient_email}: {e}')
            if attempt < max_retries:
                time.sleep(2 * attempt)
    return False


def dispatch_email_async(notification, subject, body):
    """Spawns a background thread (or Celery task) to deliver email without blocking web request."""
    recipient_email = notification.recipient.email
    if not recipient_email:
        return

    def _target():
        ok = _send_email_task_with_retry(recipient_email, subject, body)
        if ok:
            notification.email_sent = True
            notification.save(update_fields=['email_sent'])

    thread = threading.Thread(target=_target, daemon=True)
    thread.start()


def send_notification(
    recipient,
    title,
    message,
    category=Notification.Category.STATUS_CHANGE,
    actor=None,
    appointment=None,
    send_email=True,
):
    """
    Creates persistent notification with duplicate prevention,
    pushes via WebSocket in real-time, and dispatches background email.
    """
    now = timezone.now()

    # Duplicate prevention: ignore identical notification within last 3 minutes
    recent = Notification.objects.filter(
        recipient=recipient,
        category=category,
        title=title,
        message=message,
        appointment=appointment,
        created_at__gte=now - timedelta(minutes=3),
    ).first()
    if recent:
        return recent

    notif = Notification.objects.create(
        recipient=recipient,
        actor=actor,
        category=category,
        title=title,
        message=message,
        appointment=appointment,
    )

    pref, _ = NotificationPreference.objects.get_or_create(user=recipient)

    # Real-time WebSocket push (skipped when the user switched in-app alerts off)
    if pref.in_app_enabled:
        try:
            broadcast_notification(notif)
        except Exception as e:
            logger.warning(f'WebSocket notification push failed: {e}')

    # Check notification preferences before email dispatch
    if send_email and recipient.email:
        should_send = True
        if category == Notification.Category.STATUS_CHANGE and 'Approved' in title and not pref.email_on_approved:
            should_send = False
        elif category == Notification.Category.STATUS_CHANGE and ('Declined' in title or 'Rejected' in title) and not pref.email_on_rejected:
            should_send = False
        elif 'cancelled' in title.lower() and not pref.email_on_cancelled:
            should_send = False
        elif category == Notification.Category.TURN_APPROACHING and not pref.email_on_turn_approaching:
            should_send = False
        elif category == Notification.Category.TURN_CALLED and not pref.email_on_turn_called:
            should_send = False

        if should_send:
            subject = f'[FacultyConnect] {title}'
            body = (
                f'Hello {recipient.get_full_name() or recipient.username},\n\n'
                f'{message}\n\n'
                f'Log in to FacultyConnect to view your appointment or live queue.\n'
                f'FacultyConnect Department System'
            )
            dispatch_email_async(notif, subject, body)

    return notif
