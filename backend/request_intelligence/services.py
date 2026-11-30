import logging
import math
import os
import re
from datetime import timedelta

from django.utils import timezone

from config import ai_client

from .models import StudentRequest, IssueGroup, RequestAudit, FacultyExpertise

logger = logging.getLogger("facultyconnect.ai")

# Explicit, stable score bands. These are intentionally non-overlapping.
# LOW: 0-39, MEDIUM: 40-69, HIGH: 70-89, CRITICAL: 90-100.
PRIORITY_BANDS = ((90, "CRITICAL"), (70, "HIGH"), (40, "MEDIUM"), (0, "LOW"))

EMERGENCY_PATTERNS = [
    r"\b(can't|cannot|unable to) breathe\b", r"\bnot breathing\b",
    r"\bunconscious\b", r"\b(severe|heavy) bleeding\b", r"\bheart attack\b",
    r"\b(collapsed|collapse) and (not responding|unresponsive)\b",
    r"\bunresponsive\b", r"\bsevere chest pain\b",
    r"\b(i want to (die|kill myself)|i am going to hurt myself|thinking about suicide|attempting suicide|self[- ]harm)\b",
    r"\bself[- ]harm\b", r"\bfire in (the )?(building|lab|classroom|hostel|campus|room)\b",
    r"\bbeing attacked\b", r"\bsexual assault\b", r"\blife.?threatening\b",
    r"\bimmediate danger\b", r"\bsomeone is (threatening|attacking) me\b",
    r"ತುರ್ತು", r"ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ", r"ಪ್ರಜ್ಞೆ ತಪ್ಪ",
]
HIGH_IMMEDIACY = (
    "right now", "immediately", "as soon as possible", "before the exam",
    "exam is today", "exam tomorrow", "deadline today", "deadline tomorrow",
    "locked out", "cannot attend", "unable to attend", "blocked from exam",
    "submission closes", "last date today", "ನಾಳೆ", "ಇಂದು", "ತಕ್ಷಣ", "ಈಗಲೇ",
)
DISTRESS_TERMS = (
    "panicking", "panic", "terrified", "scared", "helpless", "distressed",
    "harassed", "threatened", "being bullied", "unsafe", "urgent help",
    "please help", "very worried", "ಭಯ", "ಆತಂಕ", "ಸಹಾಯ ಬೇಕು", "ತೊಂದರೆ", "ಕಿರುಕುಳ", "ಬೆದರಿಕೆ",
)


def emergency_signal(text):
    t = (text or "").lower()
    return any(re.search(pattern, t, re.I) for pattern in EMERGENCY_PATTERNS)


def _norm(value):
    """Case/whitespace/quote-insensitive form used to verify model evidence."""
    value = str(value or "").lower()
    value = value.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", value).strip(" .,;:!?\"'")


def verify_extraction(candidate, text, min_confidence=0.35):
    """Validate a model extraction. Returns a cleaned dict or raises ValueError.

    Evidence phrases must literally occur in the student's message (after
    whitespace/case normalisation), so the model cannot invent justification.
    """
    if not isinstance(candidate, dict) or not candidate:
        raise ValueError("Empty AI extraction")
    confidence = float(candidate.get("confidence", 0))
    if not math.isfinite(confidence):
        raise ValueError("Invalid AI confidence")
    confidence = max(0.0, min(1.0, confidence))
    required = ("urgency", "immediacy", "consequence", "academic_impact")
    if confidence < min_confidence or any(k not in candidate for k in required):
        raise ValueError("Incomplete or low-confidence AI extraction")
    haystack = _norm(text)
    raw_evidence = candidate.get("evidence") or []
    if not isinstance(raw_evidence, list):
        raw_evidence = []
    evidence = []
    for item in raw_evidence:
        if isinstance(item, str) and len(_norm(item)) >= 3 and _norm(item) in haystack and item.strip() not in evidence:
            evidence.append(item.strip())
    if not evidence:
        raise ValueError("AI analysis did not provide verifiable evidence from the message")
    cleaned = dict(candidate)
    cleaned["evidence"] = evidence[:6]
    cleaned["confidence"] = confidence
    if not isinstance(cleaned.get("summary"), str) or not cleaned["summary"].strip():
        cleaned["summary"] = (text or "")[:240]
    cleaned["summary"] = cleaned["summary"].strip()[:300]
    if not isinstance(cleaned.get("explanation"), str) or not cleaned["explanation"].strip():
        cleaned["explanation"] = "AI extracted evidence; priority is calculated by the application's transparent scoring rules."
    cleaned["explanation"] = cleaned["explanation"].strip()[:600]
    return cleaned


_LLM_SYSTEM = (
    "You are an evidence-extraction assistant for a college faculty request inbox. "
    "Students write in English, Kannada or a mix. Understand the real problem, not just keywords. "
    "Return ONE JSON object with exactly these keys: "
    '{"summary": "<=200 chars, neutral, factual", '
    '"category": "ACADEMIC | URGENT_ACADEMIC | ADMIN | SAFETY", '
    '"urgency": 0-5, "immediacy": 0-5, "consequence": 0-5, "academic_impact": 0-5, "distress": 0-5, '
    '"deadline_text": "deadline phrase quoted from the message, else empty", '
    '"evidence": ["exact short phrases copied verbatim from the message"], '
    '"explanation": "1-2 sentences citing the evidence", "confidence": 0-1}. '
    "Scale: 0 absent, 1 low, 3 meaningful, 5 extreme. "
    "urgency = how soon action is needed; immediacy = is it happening/blocking now; "
    "consequence = harm if ignored; academic_impact = effect on marks, attendance, eligibility or progress; "
    "distress = emotional tone only, never a substitute for concrete urgency. "
    "Calibration: a routine doubt, notes or general meeting request is 0-1 on most axes. "
    "A polite message can still be urgent; an emotional message is not automatically urgent. "
    "'Exam tomorrow and hall ticket not available' = urgency 5, immediacy 4-5, consequence 4-5. "
    "'Please explain unit 3 sometime this week' = urgency 1, immediacy 0, consequence 1. "
    "If the student says it is not urgent or gives a distant date, lower urgency and immediacy. "
    "Use SAFETY only for credible immediate physical danger or medical crisis. "
    "Do not invent deadlines, facts or consequences; leave unknown fields at 0 or empty. "
    "Do not decide the final priority; the application applies transparent score bands. "
    + ai_client.INJECTION_GUARD
)


def _llm_extract(text, now=None):
    """Extract evidence, not a final priority. Priority is assigned by our score bands."""
    if not ai_client.is_configured():
        return {}
    now = timezone.localtime(now or timezone.now())
    user = (
        f"Current local date/time: {now.strftime('%A %d %B %Y, %H:%M')} ({now.tzname() or 'local'}).\n"
        + ai_client.quote_untrusted(text)
    )
    return ai_client.chat_json(
        [{"role": "system", "content": _LLM_SYSTEM}, {"role": "user", "content": user}],
        temperature=0, max_tokens=700,
    )


def _embed(text):
    if not ai_client.is_configured():
        return []
    return ai_client.embed(text)


def _cosine(a, b):
    try:
        if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)) or not a or not b or len(a) != len(b):
            return 0
        left = [float(x) for x in a]
        right = [float(y) for y in b]
        if not all(math.isfinite(x) for x in left + right):
            return 0
        dot = sum(x * y for x, y in zip(left, right))
        na = math.sqrt(sum(x * x for x in left))
        nb = math.sqrt(sum(y * y for y in right))
        return dot / (na * nb) if na and nb else 0
    except (TypeError, ValueError, OverflowError):
        return 0


def _bounded(value):
    try:
        return max(0, min(5, int(round(float(value or 0)))))
    except (TypeError, ValueError, OverflowError):
        return 0


_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
_CALM_TERMS = (
    "no rush", "no hurry", "not urgent", "not in a hurry", "whenever you are free",
    "whenever you're free", "when you are free", "when you're free", "at your convenience",
    "no deadline", "just curious", "no problem if", "anytime",
)
_BLOCKED_TERMS = (
    "blocked", "cannot access", "can't access", "unable to", "not able to", "cannot submit",
    "can't submit", "cannot login", "can't login", "locked out", "portal", "not available",
    "not showing", "not generated", "denied", "rejected", "ಪ್ರವೇಶಿಸಲು ಆಗುತ್ತಿಲ್ಲ",
    "ಲಾಗಿನ್ ಆಗುತ್ತಿಲ್ಲ", "ಸಲ್ಲಿಸಲು ಆಗುತ್ತಿಲ್ಲ",
)
_EXAM_TERMS = (
    "exam", "test", "viva", "assessment", "internals", "ia test", "lab record",
    "semester end", "ಪ್ರಾಯೋಗಿಕ", "ಪರೀಕ್ಷೆ",
)
_SEVERE_TERMS = (
    "scholarship", "fee payment", "registration", "hall ticket", "exam form", "detained",
    "debarred", "attendance shortage", "condonation", "revaluation", "backlog",
    "internal marks", "medical certificate", "makeup exam", "re-exam",
    "ಹಾಲ್ ಟಿಕೆಟ್", "ನೋಂದಣಿ", "ಶುಲ್ಕ",
)
_WELFARE_TERMS = ("harassment", "harassed", "threatened", "unsafe", "bullying", "ragging", "ಕಿರುಕುಳ", "ಬೆದರಿಕೆ")
_MEDICAL_TERMS = ("hospital", "fever", "medical leave", "accident", "surgery", "admitted", "ill ")


def _term_pattern(term):
    """Whole-word pattern allowing simple inflections: 'exam' matches 'exams'
    but not 'example'."""
    return r"\b" + re.escape(term.strip()) + r"(?:s|es|ed|ing)?\b"


def _hits(text, terms):
    """Terms found in lower-cased text (ASCII on word boundaries)."""
    found = []
    for term in terms:
        if term.isascii():
            if re.search(_term_pattern(term), text):
                found.append(term)
        elif term in text:
            found.append(term)
    return found


def _infer_deadline(text, now=None):
    """Best-effort relative deadline from free text, or None. Used only for
    scoring when the student left the deadline field empty."""
    from datetime import datetime, time as dtime
    now = timezone.localtime(now or timezone.now())
    t = (text or "").lower()
    end_of = lambda d: timezone.make_aware(datetime.combine(d, dtime(23, 59)), now.tzinfo)
    m = re.search(r"\b(?:in|within|after)\s+(\d{1,3})\s*(minute|min|hour|hr|day)s?\b", t)
    if m:
        n = int(m.group(1))
        unit = m.group(2)
        delta = timedelta(minutes=n) if unit.startswith("min") else timedelta(hours=n) if unit in ("hour", "hr") else timedelta(days=n)
        return now + delta
    if re.search(r"\b(today|tonight|this evening|right now|immediately)\b", t) or "ಇಂದು" in t or "ಈಗಲೇ" in t:
        return end_of(now.date())
    if re.search(r"\btomorrow\b", t) or "ನಾಳೆ" in t:
        return end_of(now.date() + timedelta(days=1))
    if re.search(r"\b(day after tomorrow)\b", t):
        return end_of(now.date() + timedelta(days=2))
    for name, idx in _WEEKDAYS.items():
        if re.search(r"\b(?:by|on|before|this|next)\s+" + name + r"\b", t):
            ahead = (idx - now.weekday()) % 7 or 7
            return end_of(now.date() + timedelta(days=ahead))
    if re.search(r"\bnext week\b", t):
        return end_of(now.date() + timedelta(days=7))
    return None


def _fallback_extract(text):
    """Conservative local NLP fallback when no LLM key/network is available.

    Scores the same five dimensions as the model, records the phrases that
    triggered each decision as evidence, understands calm wording such as
    'no rush', and never labels anything SAFETY (only the emergency patterns do).
    """
    t = (text or "").lower()
    urgency, immediacy, consequence, impact, distress = 1, 0, 1, 1, 0
    category = "ACADEMIC"
    evidence = []

    def note(found):
        for term in found:
            m = re.search(_term_pattern(term), t) if term.isascii() else None
            start, end = (m.start(), m.end()) if m else (t.find(term), t.find(term) + len(term))
            if start >= 0:
                phrase = (text or "")[start:end].strip()
                if phrase and phrase.lower() not in (e.lower() for e in evidence):
                    evidence.append(phrase)

    urgent = _hits(t, HIGH_IMMEDIACY)
    exam = _hits(t, _EXAM_TERMS)
    blocked = _hits(t, _BLOCKED_TERMS)
    severe = _hits(t, _SEVERE_TERMS)
    welfare = _hits(t, _WELFARE_TERMS)
    medical = _hits(t, _MEDICAL_TERMS)
    distress_hits = _hits(t, DISTRESS_TERMS)
    calm = _hits(t, _CALM_TERMS)

    if exam:
        urgency, consequence, impact = 3, 3, 4
        note(exam[:2])
    if blocked:
        urgency, consequence, impact = max(urgency, 3), max(consequence, 3), max(impact, 3)
        note(blocked[:2])
    if urgent:
        immediacy = 4
        urgency = max(urgency, 4)
        note(urgent[:2])
    if severe:
        consequence = max(consequence, 3)
        impact = max(impact, 3)
        note(severe[:2])
    # A near deadline becomes top-tier only when the student is also blocked
    # from completing the task; merely mentioning an exam is not enough.
    if urgent and (blocked or severe) and (exam or severe):
        urgency, immediacy = 5, 5
        consequence = max(consequence, 4)
        impact = max(impact, 4)
        category = "URGENT_ACADEMIC"
    if medical and (exam or severe or "attendance" in t):
        category = "ADMIN"
        consequence = max(consequence, 3)
        impact = max(impact, 3)
        urgency = max(urgency, 3)
        note(medical[:1])
    if distress_hits:
        distress = 3
        note(distress_hits[:1])
    if welfare:
        category = "ADMIN"
        consequence = max(consequence, 4)
        urgency = max(urgency, 3)
        note(welfare[:2])
    if calm and not urgent and not welfare:
        urgency = min(urgency, 2)
        immediacy = 0
        consequence = min(consequence, 2)
        note(calm[:1])

    signals = sum(bool(x) for x in (exam, blocked, urgent, severe, welfare, medical, distress_hits))
    confidence = round(min(0.6, 0.3 + 0.06 * signals + (0.05 if evidence else 0)), 2)
    explanation = (
        "Local analysis (AI service unavailable) found: "
        + (", ".join(f'"{e}"' for e in evidence[:5]) if evidence else "no strong urgency signals")
        + ". Faculty review is required."
    )
    return {
        "summary": (text or "")[:240], "urgency": urgency, "immediacy": immediacy,
        "consequence": consequence, "academic_impact": impact, "distress": distress,
        "category": category, "evidence": evidence[:6], "explanation": explanation,
        "confidence": confidence,
    }


def _similarity_threshold():
    try:
        value = float(os.getenv("ISSUE_SIMILARITY_THRESHOLD", "0.88"))
        if not math.isfinite(value):
            return 0.88
        return max(0.50, min(1.0, value))
    except (TypeError, ValueError):
        return 0.88


def _similarity_tokens(text):
    stop = {"the", "and", "for", "that", "this", "with", "from", "have", "has", "was", "are", "but", "not", "please", "sir", "madam", "ನಾನು", "ನನಗೆ"}
    return {x for x in re.findall(r"[^\W_]{2,}", (text or "").lower(), re.UNICODE) if x not in stop}


def _recurrence_context(req, embedding=None):
    """Find this student's earlier, still-unresolved reports about the same issue.

    A declined request remains part of the history; a resolved issue does not earn
    a recurrence bonus. Similarity is deliberately conservative to avoid matching
    unrelated short messages such as "please help".
    """
    tokens = _similarity_tokens(req.transcript or req.original_message)
    if len(tokens) < 2:
        return 0, 0
    prior = StudentRequest.objects.filter(student=req.student).exclude(pk=req.pk).exclude(
        status=StudentRequest.Status.RESOLVED
    ).select_related("group").order_by("-created_at")[:150]
    matching = []
    semantic_threshold = _similarity_threshold()
    for old in prior:
        old_tokens = _similarity_tokens(old.transcript or old.original_message)
        if len(old_tokens) < 2:
            continue
        intersection = len(tokens & old_tokens)
        union_score = intersection / max(1, len(tokens | old_tokens))
        containment_score = intersection / max(1, min(len(tokens), len(old_tokens)))
        lexical_match = intersection >= 2 and (union_score >= 0.38 or containment_score >= 0.70)
        semantic_match = bool(
            embedding and old.group_id and old.group and old.group.embedding
            and _cosine(embedding, old.group.embedding) >= semantic_threshold
        )
        if lexical_match or semantic_match:
            matching.append(old)
    declines = sum(1 for old in matching if old.status == StudentRequest.Status.DECLINED)
    return min(20, len(matching)), min(20, declines)


def deterministic_score(facts, deadline, recurrence_count=0, previous_declines=0, safety=False):
    """Transparent 0-100 score with user-requested LOW/MEDIUM/HIGH bands."""
    if safety:
        return 100, StudentRequest.Priority.CRITICAL, 0
    urgency = _bounded(facts.get("urgency"))
    immediacy = _bounded(facts.get("immediacy"))
    consequence = _bounded(facts.get("consequence"))
    impact = _bounded(facts.get("academic_impact"))
    distress = _bounded(facts.get("distress"))

    # Evidence dimensions total 100: 25 + 20 + 25 + 20 + 10.
    score = urgency * 5 + immediacy * 4 + consequence * 5 + impact * 4 + distress * 2
    if deadline:
        hours = (deadline - timezone.now()).total_seconds() / 3600
        if hours <= 0:
            score += 10
        elif hours <= 6:
            score += 10
        elif hours <= 24:
            score += 8
        elif hours <= 72:
            score += 5
        elif hours <= 168:
            score += 2

    # Repeated unresolved requests count, but cannot outweigh a genuine emergency.
    recurrence_bonus = min(15, (min(recurrence_count, 5) * 2) + (min(previous_declines, 5) * 1))
    score = max(0, min(100, int(round(score + recurrence_bonus))))
    # A previously declined repeat issue must not fall back to LOW merely because
    # the student's wording is calm or concise; ensure it is visible at MEDIUM.
    if recurrence_count >= 1 and previous_declines >= 1:
        score = max(score, 40)

    if score >= 90:
        priority = StudentRequest.Priority.CRITICAL
    elif score >= 70:
        priority = StudentRequest.Priority.HIGH
    elif score >= 40:
        priority = StudentRequest.Priority.MEDIUM
    else:
        priority = StudentRequest.Priority.LOW
    return score, priority, recurrence_bonus


def _match_group(req, embedding, summary):
    """Group semantically or lexically similar reports, including offline mode."""
    candidates = IssueGroup.objects.order_by("-updated_at")[:200]
    best, best_score = None, 0.0
    incoming_tokens = _similarity_tokens(summary or req.original_message)
    threshold = _similarity_threshold()
    for group in candidates:
        semantic = _cosine(embedding, group.embedding) if embedding and group.embedding else 0.0
        group_tokens = _similarity_tokens(group.normalized_summary or group.title)
        shared = len(incoming_tokens & group_tokens)
        lexical = shared / max(1, len(incoming_tokens | group_tokens))
        containment = shared / max(1, min(len(incoming_tokens), len(group_tokens)))
        lexical_match = shared >= 2 and (lexical >= 0.38 or containment >= 0.70)
        score = max(semantic, lexical)
        if score > best_score:
            best, best_score = group, score
        if semantic >= threshold or lexical_match:
            if embedding and not group.embedding:
                group.embedding = embedding
                group.save(update_fields=["embedding", "updated_at"])
            return group, score
    group = IssueGroup.objects.create(
        title=(summary or req.original_message)[:120],
        normalized_summary=summary or req.original_message,
        embedding=embedding or [],
    )
    return group, best_score


def process_request(req, allow_ai=True):
    text = req.transcript or req.original_message
    safety = emergency_signal(text)
    if safety:
        facts = {
            "summary": text[:240], "urgency": 5, "immediacy": 5,
            "consequence": 5, "academic_impact": 0, "distress": 0,
            "category": "SAFETY", "evidence": [],
            "explanation": "Potential immediate safety/medical emergency detected. Call 112 immediately.",
            "confidence": 1.0,
        }
        confidence, ai_used = 1.0, False
    else:
        facts, ai_used = {}, False
        confidence = 0.25
        if allow_ai:
            try:
                facts = verify_extraction(_llm_extract(text, req.created_at), text)
                confidence = facts["confidence"]
                ai_used = True
            except Exception as exc:
                logger.info("AI extraction unavailable for request %s: %s", req.pk, exc)
                facts = _fallback_extract(text)
                confidence = float(facts.get("confidence", 0.25))
        else:
            facts = _fallback_extract(text)
            confidence = float(facts.get("confidence", 0.25))

    if facts.get("category") == "SAFETY" and not safety:
        # LLM-only safety suspicions are surfaced for fast human review, not auto-labelled as a verified emergency.
        facts["category"] = "ADMIN"
        facts["urgency"] = max(_bounded(facts.get("urgency")), 4)
        facts["immediacy"] = max(_bounded(facts.get("immediacy")), 3)
        facts["consequence"] = max(_bounded(facts.get("consequence")), 4)
        facts["explanation"] = (
            (facts.get("explanation") or "The AI identified a possible safety concern.")
            + " Immediate-danger keywords were not independently verified; faculty review is prioritised. "
              "If anyone is in immediate danger, call 112."
        )
    try:
        embedding = [] if (safety or not allow_ai) else _embed(facts.get("summary", text))
    except Exception:
        embedding = []
    recurrence_count, previous_declines = _recurrence_context(req, embedding)
    effective_deadline = req.deadline
    if not effective_deadline and not safety:
        effective_deadline = _infer_deadline(
            facts.get("deadline_text") or text, req.created_at
        )
        if effective_deadline and effective_deadline > timezone.now() - timedelta(days=1):
            facts["inferred_deadline"] = effective_deadline.isoformat()
        else:
            effective_deadline = None
    score, priority, recurrence_bonus = deterministic_score(
        facts, effective_deadline, recurrence_count, previous_declines, safety
    )
    summary = facts.get("summary", text[:240])
    group, similarity = _match_group(req, embedding, summary)

    category = facts.get("category", "ACADEMIC")
    if not isinstance(category, str) or category not in dict(StudentRequest.Kind.choices):
        category = "ACADEMIC"
    req.kind = category
    req.priority = priority
    req.score = score
    req.recurrence_count = recurrence_count
    req.previous_declines = previous_declines
    req.recurrence_bonus = recurrence_bonus
    req.ai_summary = summary
    evidence = facts.get("evidence") or []
    rationale = facts.get("explanation") or "Priority is calculated from urgency, immediacy, consequence, academic impact and request history."
    req.reasoning = (
        f"{rationale} Score: {score}/100 ({priority}). "
        f"Evidence factors: urgency { _bounded(facts.get('urgency')) }/5, "
        f"immediacy { _bounded(facts.get('immediacy')) }/5, "
        f"consequence { _bounded(facts.get('consequence')) }/5, "
        f"academic impact { _bounded(facts.get('academic_impact')) }/5, "
        f"distress { _bounded(facts.get('distress')) }/5. "
        f"Earlier similar requests: {recurrence_count}; previously declined: {previous_declines}; "
        f"history bonus: +{recurrence_bonus}. "
        "Repeated requests increase attention but never automatically prove urgency."
    )
    req.extracted = facts
    req.confidence = confidence
    req.analysis_source = "EMERGENCY" if safety else ("LLM" if ai_used else "RULES")
    req.group = group
    req.processed_at = timezone.now()
    req.save(update_fields=[
        "kind", "priority", "score", "recurrence_count", "previous_declines",
        "recurrence_bonus", "ai_summary", "reasoning", "extracted", "confidence",
        "analysis_source", "group", "processed_at", "updated_at",
    ])
    RequestAudit.objects.create(
        request=req, event="AI_RECOMMENDATION",
        details={
            "priority": priority, "score": score, "facts": facts,
            "ai_used": ai_used, "embedding_available": bool(embedding),
            "similarity": similarity, "recurrence_count": recurrence_count,
            "previous_declines": previous_declines, "recurrence_bonus": recurrence_bonus,
        },
    )
    return req, safety


_EXPERTISE_STOP = {
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "was", "are", "but", "not",
    "please", "sir", "madam", "need", "help", "want", "can", "cannot", "could", "would", "about",
    "my", "our", "your", "you", "how", "what", "when", "why", "doubt", "question", "request",
    "unit", "topic", "class", "exam", "assignment", "project", "lab", "course", "subject",
}


def _expertise_stems(text):
    """Lower-cased 5-letter stems so 'algorithms' matches 'algorithm'. Generic
    school words are ignored so they cannot create fake expertise matches."""
    stems = set()
    for word in re.findall(r"[a-zA-Z0-9+#]{2,}", (text or "").lower()):
        if word in _EXPERTISE_STOP:
            continue
        stems.add(word[:5] if len(word) > 5 else word)
    return stems


def recommend_faculty(text, department=None):
    """Match expertise and current open workload; unmatched requests remain safely routable."""
    from accounts.models import User
    from appointments.models import Appointment
    tokens = _expertise_stems(text)
    ranked = []
    for profile in FacultyExpertise.objects.select_related("faculty").filter(faculty__role="FACULTY"):
        faculty = profile.faculty
        if department and (faculty.department or "").lower() != department.lower():
            continue
        # Keywords and course codes are the strongest signal, subjects next.
        overlap = (
            3 * len(tokens & _expertise_stems(" ".join(str(x) for x in profile.keywords)))
            + 2 * len(tokens & _expertise_stems(" ".join(str(x) for x in profile.courses)))
            + len(tokens & _expertise_stems(" ".join(str(x) for x in profile.subjects)))
        )
        workload = StudentRequest.objects.filter(
            faculty=faculty, status__in=["NEW", "REVIEWING", "INFO", "ACCEPTED"]
        ).count() + Appointment.objects.filter(
            faculty=faculty, status__in=Appointment.ACTIVE_STATUSES
        ).count()
        if workload < profile.max_open_requests:
            ranked.append((overlap, -workload, -faculty.id, faculty))
    if ranked:
        ranked.sort(reverse=True, key=lambda x: (x[0], x[1], x[2]))
        if ranked[0][0] > 0:
            return ranked[0][3]
    candidates = User.objects.filter(role="FACULTY")
    if department:
        candidates = candidates.filter(department__iexact=department)
    workloads = [
        (StudentRequest.objects.filter(faculty=f, status__in=["NEW", "REVIEWING", "INFO", "ACCEPTED"]).count()
         + Appointment.objects.filter(faculty=f, status__in=Appointment.ACTIVE_STATUSES).count(), f.id, f)
        for f in candidates
    ]
    workloads.sort(key=lambda x: (x[0], x[1]))
    return workloads[0][2] if workloads else None
