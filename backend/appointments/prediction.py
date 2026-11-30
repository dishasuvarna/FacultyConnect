"""AI Waiting-Time Prediction Engine for FacultyConnect.

Features:
  1. Number of students ahead in queue
  2. Faculty-specific historical consultation duration (with Bayesian shrinkage)
  3. Time-of-day traffic patterns (peak morning vs midday vs late afternoon)
  4. Active serving elapsed duration
  5. Historical student skip / no-show probability
"""
import math
from datetime import timedelta
from django.db.models import Avg, F, ExpressionWrapper, DurationField
from django.utils import timezone


DEFAULT_AVG_DURATION_MINUTES = 14.0
DEPARTMENT_PRIOR_WEIGHT = 5.0
DEFAULT_SKIP_RATE = 0.08  # ~8% no-show/skip probability
DEFAULT_STD_MINUTES = 5.0  # typical spread of consultation lengths
RECENCY_DECAY = 0.93


def get_time_of_day_multiplier(dt):
    """Peak consultation hours run slightly longer; late afternoon wraps up faster."""
    hour = dt.hour
    if 11 <= hour < 13:
        return 1.12  # Peak pre-lunch discussion
    if 13 <= hour < 14:
        return 0.95
    if 14 <= hour < 16:
        return 1.05  # Afternoon project reviews
    if hour >= 16:
        return 0.88  # End of day wrap-up
    return 1.00


def get_faculty_consultation_stats(faculty):
    """
    Computes historical consultation duration statistics for a faculty member.
    Uses Bayesian shrinkage towards the department average when sample size is small.
    """
    from .models import Appointment

    completed = Appointment.objects.filter(
        faculty=faculty,
        status=Appointment.Status.COMPLETED,
        started_at__isnull=False,
        finished_at__isnull=False,
    )
    count = completed.count()

    if count == 0:
        return {
            'avg_minutes': DEFAULT_AVG_DURATION_MINUTES,
            'count': 0,
            'std_minutes': DEFAULT_STD_MINUTES,
            'skip_rate': DEFAULT_SKIP_RATE,
        }

    # Most recent consultations first, so the estimate tracks how the faculty
    # member works now rather than months ago. Recency-weighted (decay 0.93).
    durations = []
    for a in completed.order_by('-finished_at')[:50]:
        dur = (a.finished_at - a.started_at).total_seconds() / 60.0
        if 2.0 <= dur <= 60.0:  # Filter out anomalies
            durations.append(dur)

    if durations:
        weights = [RECENCY_DECAY ** i for i in range(len(durations))]
        sample_avg = sum(w * d for w, d in zip(weights, durations)) / sum(weights)
        variance = sum(w * (d - sample_avg) ** 2 for w, d in zip(weights, durations)) / sum(weights)
        sample_std = math.sqrt(variance)
    else:
        sample_avg, sample_std = DEFAULT_AVG_DURATION_MINUTES, DEFAULT_STD_MINUTES

    # Bayesian shrinkage: blend sample average with prior department average
    blended_avg = (len(durations) * sample_avg + DEPARTMENT_PRIOR_WEIGHT * DEFAULT_AVG_DURATION_MINUTES) / (
        len(durations) + DEPARTMENT_PRIOR_WEIGHT
    )
    blended_std = (len(durations) * sample_std + DEPARTMENT_PRIOR_WEIGHT * DEFAULT_STD_MINUTES) / (
        len(durations) + DEPARTMENT_PRIOR_WEIGHT
    )

    # Compute skip / no-show rate for this faculty
    all_past = Appointment.objects.filter(
        faculty=faculty,
        status__in=[
            Appointment.Status.COMPLETED,
            Appointment.Status.NO_SHOW,
            Appointment.Status.CANCELLED,
        ],
    ).count()

    no_shows = Appointment.objects.filter(
        faculty=faculty,
        status=Appointment.Status.NO_SHOW,
    ).count()

    skip_rate = (no_shows / all_past) if all_past > 5 else DEFAULT_SKIP_RATE

    return {
        'avg_minutes': round(blended_avg, 1),
        'count': count,
        'std_minutes': round(blended_std, 1),
        'skip_rate': min(0.30, max(0.02, skip_rate)),
    }


def predict_waiting_time(faculty, queue_position, appointment=None, now=None):
    """
    Predicts waiting time in minutes for an appointment in the queue.

    Returns dict:
      {
        'estimated_minutes': int,
        'min_minutes': int,
        'max_minutes': int,
        'display_text': str,
        'confidence': str ('HIGH', 'MEDIUM', 'LOW'),
      }
    """
    from .models import Appointment

    now = now or timezone.now()

    if appointment and appointment.status == Appointment.Status.SERVING:
        return {
            'estimated_minutes': 0,
            'min_minutes': 0,
            'max_minutes': 0,
            'display_text': 'Being served now',
            'confidence': 'HIGH',
        }

    if queue_position <= 0:
        return {
            'estimated_minutes': 0,
            'min_minutes': 0,
            'max_minutes': 0,
            'display_text': 'Not in active queue',
            'confidence': 'HIGH',
        }

    ahead_count = max(0, queue_position - 1)

    if ahead_count == 0:
        # Student is #1 in queue (next in line)
        # Check if anyone is currently SERVING
        serving = Appointment.objects.filter(
            faculty=faculty,
            status=Appointment.Status.SERVING,
            started_at__isnull=False,
        ).first()

        if serving:
            elapsed = max(0.0, (now - serving.started_at).total_seconds() / 60.0)
            stats = get_faculty_consultation_stats(faculty)
            remaining = max(3.0, stats['avg_minutes'] - elapsed)
            est = round(remaining)
            return {
                'estimated_minutes': est,
                'min_minutes': max(1, est - 2),
                'max_minutes': est + 4,
                'display_text': f'~{est} mins (You are next!)',
                'confidence': 'HIGH',
            }
        else:
            return {
                'estimated_minutes': 0,
                'min_minutes': 0,
                'max_minutes': 3,
                'display_text': 'Ready now (Walk into cabin)',
                'confidence': 'HIGH',
            }

    stats = get_faculty_consultation_stats(faculty)
    time_factor = get_time_of_day_multiplier(now)
    effective_rate = stats['avg_minutes'] * time_factor * (1.0 - stats['skip_rate'] * 0.4)

    # If first student is currently SERVING, compute their remaining time
    serving = Appointment.objects.filter(
        faculty=faculty,
        status=Appointment.Status.SERVING,
        started_at__isnull=False,
    ).first()

    if serving:
        elapsed = max(0.0, (now - serving.started_at).total_seconds() / 60.0)
        remaining_serving = max(3.0, stats['avg_minutes'] - elapsed)
        total_estimate = remaining_serving + (ahead_count - 1) * effective_rate
    else:
        total_estimate = ahead_count * effective_rate

    est = max(2, round(total_estimate))
    # 80% interval: consultation lengths add up, so the spread grows with the
    # square root of the number of people ahead (independent durations).
    spread = 1.28 * stats['std_minutes'] * math.sqrt(max(1, ahead_count))
    spread *= 1.0 if stats['count'] >= 10 else 1.25  # less history -> wider range
    min_est = max(1, int(math.floor(est - spread)))
    max_est = max(min_est + 3, int(math.ceil(est + spread)))
    min_est = min(min_est, est)

    confidence = 'HIGH' if stats['count'] >= 10 else ('MEDIUM' if stats['count'] >= 3 else 'LOW')

    return {
        'estimated_minutes': est,
        'min_minutes': min_est,
        'max_minutes': max_est,
        'display_text': f'~{est} mins ({min_est}–{max_est} mins)',
        'confidence': confidence,
    }


def evaluate_prediction_accuracy(test_dataset):
    """
    Evaluates MAE (Mean Absolute Error) and RMSE on historical consultation test dataset.
    test_dataset: list of tuples (actual_duration_minutes, predicted_minutes)
    """
    if not test_dataset:
        return {'mae': 0.0, 'rmse': 0.0, 'count': 0}

    errors = [abs(actual - pred) for actual, pred in test_dataset]
    squared_errors = [(actual - pred) ** 2 for actual, pred in test_dataset]

    mae = sum(errors) / len(errors)
    rmse = math.sqrt(sum(squared_errors) / len(squared_errors))

    return {
        'mae': round(mae, 2),
        'rmse': round(rmse, 2),
        'count': len(test_dataset),
        'accuracy_rate': round(max(0.0, 1.0 - (mae / DEFAULT_AVG_DURATION_MINUTES)) * 100, 1),
    }
