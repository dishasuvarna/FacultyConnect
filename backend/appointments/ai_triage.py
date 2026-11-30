"""Evidence-based priority analysis for appointment requests.

The local fallback is immediate and deterministic. If an OpenAI key is configured,
a background pass refines the evidence without delaying appointment creation.
"""
import os
import re
import math

from django.db import close_old_connections

from .models import Appointment


def _tokens(text):
    stop = {"the", "and", "for", "that", "this", "with", "from", "have", "has",
            "was", "are", "but", "not", "please", "sir", "madam", "need", "help"}
    return {x for x in re.findall(r"[^\W_]{2,}", (text or "").lower(), re.UNICODE) if x not in stop}


def _recurrence(appointment):
    tokens = _tokens(appointment.reason)
    if len(tokens) < 2:
        return 0, 0, []
    prior = Appointment.objects.filter(
        student_id=appointment.student_id,
        faculty_id=appointment.faculty_id,
    ).exclude(pk=appointment.pk).order_by("-created_at")[:100]
    matching = []
    for old in prior:
        old_tokens = _tokens(old.reason)
        shared = len(tokens & old_tokens)
        if shared < 2:
            continue
        jaccard = shared / max(1, len(tokens | old_tokens))
        containment = shared / max(1, min(len(tokens), len(old_tokens)))
        if jaccard >= 0.38 or containment >= 0.70:
            matching.append(old)
    unresolved = [
        old for old in matching
        if old.status in (Appointment.Status.PENDING, Appointment.Status.APPROVED,
                          Appointment.Status.REJECTED)
    ]
    declined = [old for old in unresolved if old.status == Appointment.Status.REJECTED]
    declines = len(declined)
    decline_reasons = [old.faculty_response_reason.strip()[:240] for old in declined if old.faculty_response_reason.strip()][:5]
    return min(20, len(unresolved)), min(20, declines), decline_reasons


def _bounded(value):
    try:
        return max(0, min(5, int(round(float(value or 0)))))
    except (TypeError, ValueError, OverflowError):
        return 0


def _fallback(text):
    # Shared conservative language understanding used by the standalone request inbox.
    from request_intelligence.services import _fallback_extract, emergency_signal

    emergency = emergency_signal(text)
    facts = _fallback_extract(text)
    if emergency:
        facts.update({
            "category": "SAFETY", "urgency": 5, "immediacy": 5,
            "consequence": 5, "academic_impact": 0, "distress": 0,
            "explanation": "Potential immediate safety/medical emergency. Call 112; do not wait for a faculty appointment.",
            "confidence": 1.0,
        })
    return facts, emergency


def _extract(text, use_llm):
    facts, emergency = _fallback(text)
    if emergency or not use_llm or not os.getenv("OPENAI_API_KEY", "").strip():
        return facts, "EMERGENCY" if emergency else "RULES", emergency

    try:
        from request_intelligence.services import _llm_extract, verify_extraction
        candidate = verify_extraction(_llm_extract(text), text)
        return candidate, "LLM", False
    except Exception:
        facts["explanation"] = (
            (facts.get("explanation") or "Local evidence-based analysis was used.")
            + " The language-model service was unavailable or returned unverified evidence."
        )
        return facts, "RULES", False


def _score(facts, recurrence_count=0, previous_declines=0, emergency=False, deadline=None):
    if emergency:
        return 100, "CRITICAL", 0
    urgency = _bounded(facts.get("urgency"))
    immediacy = _bounded(facts.get("immediacy"))
    consequence = _bounded(facts.get("consequence"))
    impact = _bounded(facts.get("academic_impact"))
    distress = _bounded(facts.get("distress"))

    # Maximum 100 points: urgency 25, immediacy 20, consequence 25,
    # academic impact 20, emotional distress 10.
    base = urgency * 5 + immediacy * 4 + consequence * 5 + impact * 4 + distress * 2
    if deadline:
        # Only a deadline the student typed in counts (not one guessed from the wording).
        from django.utils import timezone
        hours = (deadline - timezone.now()).total_seconds() / 3600
        if hours <= 24:
            base += 10 if hours <= 6 else 8
        elif hours <= 72:
            base += 5
        elif hours <= 168:
            base += 2
    recurrence_bonus = min(15, min(recurrence_count, 5) * 2 + min(previous_declines, 5))
    score = min(100, max(0, int(round(base + recurrence_bonus))))
    if recurrence_count >= 1 and previous_declines >= 1:
        score = max(score, 40)
    if score >= 90:
        priority = "CRITICAL"
    elif score >= 70:
        priority = "HIGH"
    elif score >= 40:
        priority = "MEDIUM"
    else:
        priority = "LOW"
    return score, priority, recurrence_bonus


def analyze_appointment(appointment, use_llm=False):
    """Persist a transparent recommendation; faculty retains final authority."""
    text = (appointment.reason or "").strip()
    facts, source, emergency = _extract(text, use_llm)
    recurrence_count, previous_declines, previous_decline_reasons = _recurrence(appointment)
    score, priority, bonus = _score(
        facts, recurrence_count, previous_declines, emergency,
        deadline=appointment.deadline,
    )
    appointment.priority = priority
    appointment.priority_score = score
    appointment.is_emergency = emergency
    appointment.ai_source = source
    summary = facts.get("summary") if isinstance(facts.get("summary"), str) else text
    explanation = facts.get("explanation") if isinstance(facts.get("explanation"), str) else "Priority combines urgency, immediacy, consequence, academic impact and request history."
    evidence = facts.get("evidence") if isinstance(facts.get("evidence"), list) else []
    appointment.ai_analysis = {
        "summary": (summary or text)[:240],
        "category": facts.get("category", "ACADEMIC"),
        "urgency": _bounded(facts.get("urgency")),
        "immediacy": _bounded(facts.get("immediacy")),
        "consequence": _bounded(facts.get("consequence")),
        "academic_impact": _bounded(facts.get("academic_impact")),
        "distress": _bounded(facts.get("distress")),
        "evidence": [x for x in evidence[:6] if isinstance(x, str)],
        "explanation": explanation,
        "confidence": float(facts.get("confidence", 0.25)) if math.isfinite(float(facts.get("confidence", 0.25))) else 0.25,
        "recurrence_count": recurrence_count,
        "previous_declines": previous_declines,
        "previous_decline_reasons": previous_decline_reasons,
        "recurrence_bonus": bonus,
        "score_band": priority,
        "deadline": appointment.deadline.isoformat() if appointment.deadline else None,
    }
    appointment.save(update_fields=[
        "priority", "priority_score", "is_emergency", "ai_source",
        "ai_analysis", "updated_at",
    ])
    return appointment


def process_appointment_ai(appointment_id):
    """Best-effort background refinement; failures leave the local result intact."""
    try:
        close_old_connections()
        appointment = Appointment.objects.select_related("student", "faculty").get(pk=appointment_id)
        analyze_appointment(appointment, use_llm=True)
        from .services import recompute_queue
        recompute_queue(appointment.faculty)
        appointment.refresh_from_db()
        from realtime.events import broadcast_appointment_updated
        broadcast_appointment_updated(appointment)
    except Exception:
        # The persisted local analysis remains usable if the optional model fails.
        pass
    finally:
        close_old_connections()
