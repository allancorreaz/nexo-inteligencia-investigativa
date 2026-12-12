from django.db import connection
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from .models import Evidence, IngestionRun, Source
from .serializers import EvidenceSerializer, IngestionRunSerializer, SourceSerializer

@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    try:
        connection.ensure_connection()
        database = "ok"
    except Exception:
        database = "unavailable"
    return Response({
        "application": "NEXO",
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "timestamp": timezone.now().isoformat(),
        "note": "Health check técnico; não representa status de fontes externas.",
    })

class SourceViewSet(viewsets.ModelViewSet):
    queryset = Source.objects.all()
    serializer_class = SourceSerializer

class IngestionRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = IngestionRun.objects.select_related("source").all()
    serializer_class = IngestionRunSerializer

class EvidenceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Evidence.objects.select_related("source", "ingestion_run").all()
    serializer_class = EvidenceSerializer
