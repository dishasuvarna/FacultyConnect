from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from .models import AcademicArtifact
from .services import generate

def faculty_only(user):
    return getattr(user, "role", "") == "FACULTY" or bool(getattr(user, "is_staff", False))

class AcademicAssistantView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        if not faculty_only(request.user):
            return Response({"detail":"Faculty access only."}, status=403)
        items = AcademicArtifact.objects.filter(faculty=request.user)[:20]
        return Response([{"id":x.id,"task":x.task,"subject":x.subject,"topic":x.topic,"provider":x.provider,"created_at":x.created_at,"output":x.output} for x in items])

    def post(self, request):
        if not faculty_only(request.user):
            return Response({"detail":"Faculty access only."}, status=403)
        try:
            task = str(request.data.get("task", ""))
            output, provider, inputs = generate(task, request.data, request.FILES.get("file"))
        except (ValueError, TypeError) as exc:
            return Response({"detail":str(exc)}, status=400)
        ai_note = inputs.pop("ai_note", "")
        artifact = AcademicArtifact.objects.create(faculty=request.user, task=task, subject=inputs["subject"], topic=inputs["topic"], inputs={k:v for k,v in inputs.items() if k != "source_text"}, output=output, provider=provider)
        notice = "Review and edit this draft before sharing it with students."
        if ai_note:
            notice = ai_note + " " + notice
        return Response({"id":artifact.id,"task":artifact.task,"subject":artifact.subject,"topic":artifact.topic,"provider":provider,"output":output,"created_at":artifact.created_at,"notice":notice}, status=201)
