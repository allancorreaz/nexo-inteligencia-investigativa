from django.db import connection
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source
from .serializers import (\n    EntityIdentifierSerializer, EntitySerializer, EvidenceSerializer,\n    IngestionRunSerializer, RelationshipSerializer, SourceSerializer,\n)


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


@api_view(["GET"])
@permission_classes([AllowAny])
def pncp_contracts(request):
    """Read-only endpoint for public PNCP contract evidence already ingested."""
    try:
        page = max(1, int(request.query_params.get("page", "1")))
        page_size = min(100, max(1, int(request.query_params.get("page_size", "20"))))
    except ValueError:
        return Response({"detail": "page e page_size devem ser números inteiros."}, status=400)

    queryset = Evidence.objects.filter(
        source__name="Portal Nacional de Contratações Públicas (PNCP)"
    ).order_by("-collected_at")
    total = queryset.count()
    start = (page - 1) * page_size
    items = []
    for evidence in queryset[start:start + page_size]:
        record = evidence.metadata.get("record", {})
        if not isinstance(record, dict):
            continue
        items.append({
            "evidence_id": str(evidence.id),
            "external_id": evidence.external_id,
            "sha256": evidence.sha256,
            "collected_at": evidence.collected_at.isoformat(),
            "source_url": evidence.source_url,
            "record": record,
        })
    return Response({
        "source": "PNCP",
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": items,
        "note": "Dados públicos coletados; cada item deve ser interpretado com sua fonte e contexto.",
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



class EntityViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Entity.objects.select_related("municipality", "state").prefetch_related("source_evidence").all()
    serializer_class = EntitySerializer


class EntityIdentifierViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = EntityIdentifier.objects.select_related("entity", "source_evidence").all()
    serializer_class = EntityIdentifierSerializer


class RelationshipViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Relationship.objects.select_related(
        "source_entity", "target_entity"
    ).prefetch_related("evidence").all()
    serializer_class = RelationshipSerializer
