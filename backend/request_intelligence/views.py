import json, os, urllib.request, threading
from django.db import IntegrityError, transaction
from django.db.models import Case, When, Value, IntegerField
from django.utils import timezone, dateparse
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from .models import StudentRequest, RequestAudit, EmergencyContact
from .services import process_request, emergency_signal, recommend_faculty

def is_admin(user):
    return bool(getattr(user, "is_staff", False) or getattr(user, "role", "") == "ADMIN")

def is_faculty(user):
    return is_admin(user) or getattr(user,"role","") == "FACULTY"

def serialize(r, include_student=True, include_related=False):
    group=r.group
    data={"id":r.id,"student":r.student_id,"student_name":r.student.get_full_name() or r.student.username,
      "faculty":r.faculty_id,"faculty_name":(r.faculty.get_full_name() or r.faculty.username) if r.faculty else None,
      "original_message":r.original_message,"transcript":r.transcript,"ai_summary":r.ai_summary,
      "kind":r.kind,"priority":r.override_priority or r.priority,"recommended_priority":r.priority,
       "score":r.score,"reasoning":r.reasoning,"extracted":r.extracted,"confidence":r.confidence,
      "recurrence_count":r.recurrence_count,"previous_declines":r.previous_declines,
      "recurrence_bonus":r.recurrence_bonus,"analysis_source":r.analysis_source,
      "deadline":r.deadline,"status":r.status,"group_id":r.group_id,
      "affected_students":group.affected_students if group else 1,"created_at":r.created_at,
      "faculty_override_reason":r.faculty_override_reason,"response_reason":r.response_reason}
    if group:
        data["student_history"]=[
            {"id":x.id,"message":x.original_message[:220],"status":x.status,
             "priority":x.override_priority or x.priority,"created_at":x.created_at,
             "response_reason":x.response_reason}
            for x in group.requests.filter(student_id=r.student_id).exclude(pk=r.pk).order_by("-created_at")[:10]
        ]
        if include_related:
            data["similar_requests"]=[{"id":x.id,"message":x.original_message[:220],"priority":x.override_priority or x.priority}
                for x in group.requests.filter(faculty_id=r.faculty_id).exclude(pk=r.pk).order_by("-created_at")[:10]]
        else:
            data["similar_requests"]=[]
    else:
        data["student_history"]=[]
        data["similar_requests"]=[]
    if not include_student: data.pop("student_name",None)
    return data

class RequestCollection(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        qs=StudentRequest.objects.select_related("student","faculty","group")
        if is_admin(request.user):
            pass
        elif is_faculty(request.user):
            qs=qs.filter(faculty=request.user)
        else:
            qs=qs.filter(student=request.user)
        # A faculty override controls ordering; otherwise use the AI recommendation.
        rank = Case(
            When(override_priority="CRITICAL", then=Value(4)),
            When(override_priority="HIGH", then=Value(3)),
            When(override_priority="MEDIUM", then=Value(2)),
            When(override_priority="LOW", then=Value(1)),
            When(priority="CRITICAL", then=Value(4)),
            When(priority="HIGH", then=Value(3)),
            When(priority="MEDIUM", then=Value(2)),
            default=Value(1), output_field=IntegerField(),
        )
        status_rank = Case(
            When(status="RESOLVED", then=Value(0)),
            When(status="DECLINED", then=Value(1)),
            default=Value(2), output_field=IntegerField(),
        )
        qs=qs.annotate(priority_rank=rank, status_rank=status_rank).order_by("-status_rank", "-priority_rank", "-score", "created_at", "id")
        return Response([serialize(x, is_faculty(request.user), is_faculty(request.user)) for x in qs[:300]])
    def post(self,request):
        if getattr(request.user,"role","")!="STUDENT": return Response({"detail":"Only students can submit requests."},status=403)
        msg=str(request.data.get("message","")).strip()
        if not msg: return Response({"detail":"Describe your request."},status=400)
        if len(msg) > 8000: return Response({"detail":"Keep the request under 8,000 characters so it can be analysed reliably."},status=400)
        deadline_raw=request.data.get("deadline") or None
        deadline_value=None
        if deadline_raw:
            try:
                deadline_value=dateparse.parse_datetime(str(deadline_raw))
                if deadline_value is None: raise ValueError("Invalid date")
                if timezone.is_naive(deadline_value): deadline_value=timezone.make_aware(deadline_value, timezone.get_current_timezone())
            except (TypeError, ValueError, OverflowError):
                return Response({"detail":"Use a valid deadline date and time."},status=400)
        key=request.headers.get("Idempotency-Key") or request.data.get("idempotency_key") or None
        if key is not None:
            key = str(key).strip()[:100] or None
        faculty_id=request.data.get("faculty")
        faculty=None
        if faculty_id:
            from accounts.models import User
            faculty=User.objects.filter(pk=faculty_id,role="FACULTY").first()
            if not faculty: return Response({"detail":"Invalid faculty."},status=400)
        else:
            faculty=recommend_faculty(msg, getattr(request.user,"department",None))
        try:
            with transaction.atomic():
                req=StudentRequest.objects.create(student=request.user,faculty=faculty,original_message=msg,
                    transcript=str(request.data.get("transcript",""))[:20000],deadline=deadline_value,idempotency_key=key)
        except IntegrityError:
            existing = StudentRequest.objects.filter(student=request.user, idempotency_key=key).first() if key else None
            if existing:
                emergency=emergency_signal(msg)
                return Response({"request":serialize(existing,False,False),"emergency":emergency,"emergency_number":"112" if emergency else None,"message":"Existing submission returned (idempotent)."},status=200)
            return Response({"detail":"The request could not be saved because of a data conflict. Please retry."},status=409)
        RequestAudit.objects.create(request=req,actor=request.user,event="SUBMITTED",details={"source":request.data.get("source","typed")})
        # Durable row exists before optional AI/network work. Failures leave a valid fallback request.
        emergency=emergency_signal(msg)
        contacts=list(EmergencyContact.objects.filter(active=True).values("name","phone","role"))
        if emergency:
            # Immediate deterministic emergency path: no LLM/embedding/faculty dependency.
            req.kind="SAFETY"; req.priority="CRITICAL"; req.score=100
            req.analysis_source="EMERGENCY"
            req.ai_summary=msg[:240]; req.reasoning="Potential immediate safety/medical emergency. Call 112; faculty consultation is not emergency care."
            req.extracted={"category":"SAFETY","urgency":5,"consequence":5,"academic_impact":0}
            req.processed_at=timezone.now()
            req.save(update_fields=["kind","priority","score","analysis_source","ai_summary","reasoning","extracted","processed_at"])
            RequestAudit.objects.create(request=req,event="EMERGENCY_ESCALATION",details={"emergency_number":"112","contacts":len(contacts)})
            threading.Thread(target=_notify_responders,args=(req,contacts),daemon=True).start()
        else:
            # A fallback recommendation is persisted immediately; optional AI runs after response.
            req,_=process_request(req,allow_ai=False)
            # Avoid a redundant worker in offline mode; the deterministic analysis is complete.
            if os.getenv("OPENAI_API_KEY"):
                threading.Thread(target=_process_ai_background,args=(req.id,),daemon=True).start()
        _broadcast_request_event(req, "intelligent_request_created")
        return Response({"request":serialize(req,False,False),"emergency":emergency,"emergency_number":"112" if emergency else None,"campus_contacts":contacts if emergency else [],"message":"Emergency escalation initiated." if emergency else "Request saved. AI analysis is processing."},status=201)

class RequestDetail(APIView):
    permission_classes=[IsAuthenticated]
    def get_object(self,request,pk):
        r=StudentRequest.objects.select_related("student","faculty","group").filter(pk=pk).first()
        if not r: return None
        if is_admin(request.user): return r
        if is_faculty(request.user) and r.faculty_id==request.user.id: return r
        if r.student_id==request.user.id: return r
        return None
    def get(self,request,pk):
        r=self.get_object(request,pk)
        return Response(serialize(r, is_faculty(request.user), is_faculty(request.user)) if r else {"detail":"Not found."},status=200 if r else 404)
    def patch(self,request,pk):
        r=self.get_object(request,pk)
        if not r: return Response({"detail":"Not found."},status=404)
        if not is_faculty(request.user): return Response({"detail":"Faculty authority required."},status=403)
        action=request.data.get("action")
        allowed={"accept":"ACCEPTED","decline":"DECLINED","more_info":"INFO","resolve":"RESOLVED","escalate":"ESCALATED","review":"REVIEWING"}
        if action not in allowed: return Response({"detail":"Unsupported action."},status=400)
        reason=str(request.data.get("reason","")).strip()
        if action in ("decline","escalate","more_info") and not reason: return Response({"detail":"A clear reason or requested information is required."},status=400)
        with transaction.atomic():
            r=StudentRequest.objects.select_for_update().get(pk=r.pk)
            r.status=allowed[action]; r.response_reason=reason
            if request.data.get("priority") in dict(StudentRequest.Priority.choices):
                if not reason: return Response({"detail":"Override reason is required."},status=400)
                r.override_priority=request.data["priority"]; r.faculty_override_reason=reason
            r.save()
            RequestAudit.objects.create(request=r,actor=request.user,event=action.upper(),details={"reason":reason,"priority_override":r.override_priority})
        _broadcast_request_event(r, "intelligent_request_updated")
        return Response(serialize(r,True,True))

class SpeechToText(APIView):
    permission_classes=[IsAuthenticated]
    def post(self,request):
        audio=request.FILES.get("audio")
        if not audio: return Response({"detail":"Audio file is required."},status=400)
        if audio.size>20*1024*1024: return Response({"detail":"Audio must be under 20 MB."},status=400)
        key=os.getenv("OPENAI_API_KEY")
        if not key: return Response({"detail":"Speech service is not configured. Use typed input or browser dictation."},status=503)
        # Whisper multipart upload
        boundary="----FacultyConnectAudioBoundary"
        chunks=[]
        def field(name,value,filename=None,ctype=None):
            chunks.extend([f"--{boundary}\r\n".encode(),(f'Content-Disposition: form-data; name="{name}"'+(f'; filename="{filename}"' if filename else '')+'\r\n').encode()])
            if ctype: chunks.append(f"Content-Type: {ctype}\r\n".encode())
            chunks.extend([b"\r\n",value if isinstance(value,bytes) else str(value).encode(),b"\r\n"])
        field("model",os.getenv("WHISPER_MODEL","whisper-1")); field("language",request.data.get("language","en"))
        field("file",audio.read(),audio.name,audio.content_type or "audio/webm")
        chunks.append(f"--{boundary}--\r\n".encode())
        req=urllib.request.Request(os.getenv("AI_TRANSCRIPT_URL","https://api.openai.com/v1/audio/transcriptions"),data=b"".join(chunks),headers={"Authorization":f"Bearer {key}","Content-Type":f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req,timeout=45) as response: result=json.loads(response.read().decode())
            return Response({"transcript":result.get("text","")})
        except Exception:
            return Response({"detail":"Transcription temporarily unavailable. Please type or retry."},status=503)

def _notify_responders(req,contacts):
    # Optional independent campus responder webhook; never blocks 112 instructions.
    url=os.getenv("CAMPUS_EMERGENCY_WEBHOOK")
    if not url: return
    try:
        payload=json.dumps({"request_id":req.id,"category":"SAFETY","message":req.original_message[:1000],"student_id":req.student_id,"contacts":contacts,"created_at":req.created_at.isoformat()}).encode()
        urllib.request.urlopen(urllib.request.Request(url,data=payload,headers={"Content-Type":"application/json"}),timeout=5).read()
    except Exception:
        RequestAudit.objects.create(request=req,event="RESPONDER_NOTIFICATION_FAILURE",details={})


def _broadcast_request_event(req, event):
    try:
        from realtime.events import send_group_event
        payload={"id":req.id,"student":req.student_id,"faculty":req.faculty_id,"status":req.status,"priority":req.override_priority or req.priority}
        send_group_event(f"user_{req.student_id}",event,payload)
        if req.faculty_id:
            send_group_event(f"faculty_{req.faculty_id}",event,payload)
    except Exception:
        # WebSocket failures must never roll back a saved request.
        pass
    try:
        from notifications.models import Notification
        recipients=[]
        if req.faculty_id: recipients.append(req.faculty)
        if event=="intelligent_request_updated": recipients.append(req.student)
        for recipient in recipients:
            Notification.objects.create(recipient=recipient,category="SYSTEM",
                title="New intelligent request" if event.endswith("created") else "Request updated",
                message=f"Request #{req.id}: {req.priority} priority · {req.status}")
    except Exception:
        pass


def _process_ai_background(request_id):
    from django.db import close_old_connections
    from .models import StudentRequest
    try:
        close_old_connections()
        req=StudentRequest.objects.select_related("student","faculty").get(pk=request_id)
        if req.kind=="SAFETY": return
        req,safety=process_request(req,allow_ai=True)
        if safety:
            contacts=list(EmergencyContact.objects.filter(active=True).values("name","phone","role"))
            RequestAudit.objects.create(request=req,event="EMERGENCY_ESCALATION",details={"emergency_number":"112","contacts":len(contacts),"source":"AI_context_review"})
            threading.Thread(target=_notify_responders,args=(req,contacts),daemon=True).start()
        _broadcast_request_event(req,"intelligent_request_updated")
    except Exception as exc:
        try:
            RequestAudit.objects.create(request_id=request_id,event="AI_BACKGROUND_FAILURE",details={"error":str(exc)[:300]})
        except Exception:
            pass
    finally:
        close_old_connections()
