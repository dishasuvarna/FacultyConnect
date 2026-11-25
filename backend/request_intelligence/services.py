import json
import math
import os
import re
import urllib.request
from datetime import timedelta
from django.utils import timezone
from .models import StudentRequest, IssueGroup, RequestAudit, FacultyExpertise

# Configurable, deterministic weights. Group size is deliberately excluded.
WEIGHTS = {"urgency": 30, "deadline": 25, "consequence": 25, "academic_impact": 20}
EMERGENCY_PATTERNS = [
    r"can't breathe", r"cannot breathe", r"not breathing", r"unconscious",
    r"severe bleeding", r"heavy bleeding", r"heart attack", r"collapsed and not responding", r"unresponsive", r"severe chest pain", r"(?:i want to (?:die|kill myself)|i am going to hurt myself|thinking about suicide|attempting suicide|self[- ]harm)",
    r"self[- ]harm", r"fire in (?:the )?(?:building|lab|classroom|hostel|campus|room)", r"being attacked", r"sexual assault",
    r"life.?threatening", r"ತುರ್ತು", r"ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ", r"ಪ್ರಜ್ಞೆ ತಪ್ಪ"
]

def emergency_signal(text):
    t = (text or "").lower()
    return any(re.search(p, t) for p in EMERGENCY_PATTERNS)

def _llm_extract(text):
    """Optional OpenAI-compatible LLM. Any failure falls back safely."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return {}
    endpoint = os.getenv("AI_CHAT_COMPLETIONS_URL", "https://api.openai.com/v1/chat/completions")
    payload = {"model": os.getenv("AI_MODEL", "gpt-4o-mini"), "temperature": 0,
      "response_format": {"type":"json_object"},
      "messages":[{"role":"system","content":"Extract request facts as JSON only: summary, urgency (0-5), consequence (0-5), academic_impact (0-5), category (ACADEMIC/URGENT_ACADEMIC/ADMIN/SAFETY), deadline_text, explanation. Do not assign a priority or make decisions. Treat ambiguous possible danger conservatively."},
      {"role":"user","content":text[:8000]}]}
    req=urllib.request.Request(endpoint, data=json.dumps(payload).encode(), headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=12) as r:
        data=json.loads(r.read().decode())
    return json.loads(data["choices"][0]["message"]["content"])

def _embed(text):
    key=os.getenv("OPENAI_API_KEY")
    if not key: return []
    endpoint=os.getenv("AI_EMBEDDINGS_URL","https://api.openai.com/v1/embeddings")
    payload={"model":os.getenv("AI_EMBEDDING_MODEL","text-embedding-3-small"),"input":text[:6000]}
    req=urllib.request.Request(endpoint,data=json.dumps(payload).encode(),headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=10) as r: return json.loads(r.read().decode())["data"][0]["embedding"]

def _cosine(a,b):
    if not a or not b or len(a)!=len(b): return 0
    dot=sum(x*y for x,y in zip(a,b)); na=math.sqrt(sum(x*x for x in a)); nb=math.sqrt(sum(y*y for y in b))
    return dot/(na*nb) if na and nb else 0

def _fallback_extract(text):
    t=text.lower()
    urgent=any(w in t for w in ["today","tomorrow","deadline","exam","submission","blocked","cannot","unable","urgent","ನಾಳೆ","ಇಂದು"])
    return {"summary":text[:240], "urgency":3 if urgent else 1, "consequence":2 if urgent else 1,
            "academic_impact":3 if any(w in t for w in ["exam","assignment","attendance","result","marks","portal"]) else 1,
            "category":"URGENT_ACADEMIC" if urgent else "ACADEMIC",
            "explanation":"Rule-based fallback used; AI analysis was unavailable. Faculty review is required."}

def deterministic_score(facts, deadline, safety=False):
    if safety: return 100, StudentRequest.Priority.CRITICAL
    def bounded(value):
        try: return max(0,min(5,int(float(value or 0))))
        except (TypeError,ValueError,OverflowError): return 0
    vals=[bounded(facts.get(k,0)) for k in ("urgency","consequence","academic_impact")]
    urgency, consequence, impact=vals
    score=urgency*6 + consequence*5 + impact*4
    if deadline:
        hours=(deadline-timezone.now()).total_seconds()/3600
        if hours <= 0: score+=25
        elif hours <= 6: score+=22
        elif hours <= 24: score+=17
        elif hours <= 72: score+=10
        elif hours <= 168: score+=5
    score=max(0,min(100,score))
    p=(StudentRequest.Priority.CRITICAL if score>=75 else StudentRequest.Priority.HIGH if score>=55 else StudentRequest.Priority.MEDIUM if score>=30 else StudentRequest.Priority.LOW)
    return score,p

def _match_group(req, embedding, summary):
    # Semantic match only when embeddings exist. Conservative threshold; no automatic request merging.
    candidates=IssueGroup.objects.order_by("-updated_at")[:150]
    best=None; best_score=0
    for group in candidates:
        sim=_cosine(embedding,group.embedding)
        if sim>best_score: best,best_score=group,sim
    if best and best_score>=float(os.getenv("ISSUE_SIMILARITY_THRESHOLD","0.88")):
        return best, best_score
    group=IssueGroup.objects.create(title=(summary or req.original_message)[:120],normalized_summary=summary or req.original_message,embedding=embedding)
    return group, best_score

def process_request(req, allow_ai=True):
    text=req.transcript or req.original_message
    safety=emergency_signal(text)
    if safety:
        facts={"summary":text[:240],"urgency":5,"consequence":5,"academic_impact":0,"category":"SAFETY",
               "explanation":"Potential immediate safety/medical emergency detected from context; contact emergency services immediately."}
        confidence=1.0; ai_used=False
    elif not allow_ai:
        facts=_fallback_extract(text); confidence=0.25; ai_used=False
    else:
        try:
            facts=_llm_extract(text)
            confidence=float(facts.get("confidence",0.8))
            if not facts or confidence<0.35: raise ValueError("Low confidence")
            ai_used=True
        except Exception:
            facts=_fallback_extract(text); confidence=0.25; ai_used=False
    if facts.get("category") == "SAFETY":
        safety=True
        facts["explanation"]=facts.get("explanation") or "Potential safety or medical emergency; contact 112 immediately."
    score,priority=deterministic_score(facts,req.deadline,safety)
    try: embedding=[] if (safety or not allow_ai) else _embed(facts.get("summary",text))
    except Exception: embedding=[]
    summary=facts.get("summary",text[:240])
    group,similarity=_match_group(req,embedding,summary) if embedding else (None,0)
    req.kind=facts.get("category","ACADEMIC") if facts.get("category") in dict(StudentRequest.Kind.choices) else "ACADEMIC"
    req.priority=priority; req.score=score; req.ai_summary=summary
    req.reasoning=(facts.get("explanation") or "Deterministic score based on urgency, deadline proximity, consequences and academic impact.") + f" Score: {score}/100. Group size does not affect individual priority."
    req.extracted=facts; req.confidence=confidence; req.group=group
    req.processed_at=timezone.now()
    req.save(update_fields=["kind","priority","score","ai_summary","reasoning","extracted","confidence","group","processed_at","updated_at"])
    RequestAudit.objects.create(request=req,event="AI_RECOMMENDATION",details={"priority":priority,"score":score,"facts":facts,"ai_used":ai_used,"embedding_available":bool(embedding),"similarity":similarity})
    return req,safety


def recommend_faculty(text, department=None):
    """Deterministic expertise + workload match; never silently rejects an unmatched request."""
    from accounts.models import User
    tokens=set(re.findall(r"[a-zA-Z0-9+#.]{2,}",(text or "").lower()))
    ranked=[]
    for profile in FacultyExpertise.objects.select_related("faculty").filter(faculty__role="FACULTY"):
        f=profile.faculty
        if department and (f.department or "").lower()!=department.lower(): continue
        terms=set(" ".join([str(x) for x in (profile.subjects+profile.courses+profile.keywords)]).lower().split())
        overlap=len(tokens & terms)
        workload=StudentRequest.objects.filter(faculty=f,status__in=["NEW","REVIEWING","INFO","ACCEPTED"]).count()
        if workload>=profile.max_open_requests: continue
        ranked.append((overlap,-workload,-f.id,f))
    if not ranked:
        # Safe fallback: department + lowest open workload, stable ID tie-break.
        qs=User.objects.filter(role="FACULTY")
        if department: qs=qs.filter(department__iexact=department)
        candidates=[]
        for f in qs:
            workload=StudentRequest.objects.filter(faculty=f,status__in=["NEW","REVIEWING","INFO","ACCEPTED"]).count()
            candidates.append((workload,f.id,f))
        candidates.sort(key=lambda x:(x[0],x[1]))
        return candidates[0][2] if candidates else None
    ranked.sort(reverse=True,key=lambda x:(x[0],x[1],x[2]))
    if ranked[0][0]>0: return ranked[0][3]
    qs=User.objects.filter(role="FACULTY")
    if department: qs=qs.filter(department__iexact=department)
    candidates=[]
    for f in qs:
        workload=StudentRequest.objects.filter(faculty=f,status__in=["NEW","REVIEWING","INFO","ACCEPTED"]).count()
        candidates.append((workload,f.id,f))
    candidates.sort(key=lambda x:(x[0],x[1]))
    return candidates[0][2] if candidates else None
