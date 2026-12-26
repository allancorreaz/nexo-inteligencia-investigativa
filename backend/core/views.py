from django.db import connection, transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.filters import SearchFilter
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response

from .models import (
    Alert, AlertReviewEvent, AnalysisRule, AnalysisRun, CaseEvent, CaseNote, Entity,
    EntityIdentifier, EntityResolutionCandidate, EntityResolutionReviewEvent, Evidence, IngestionRun, InvestigationCase, PublicRole, Relationship, Source,
)
from .serializers import (
    AlertReviewEventSerializer, AlertSerializer, AnalysisRuleSerializer, CaseEventSerializer,
    AnalysisRunSerializer, CaseNoteSerializer, EntityIdentifierSerializer, EntitySerializer, InvestigationCaseSerializer,
    EntityResolutionCandidateSerializer, EvidenceSerializer, IngestionRunSerializer, PublicRoleSerializer, RelationshipSerializer,
    SourceSerializer,
)


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request):
    """Process liveness endpoint; deliberately does not depend on PostgreSQL."""
    return Response({
        "application": "NEXO",
        "status": "ok",
        "database": "not_checked",
        "timestamp": timezone.now().isoformat(),
    })


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([])
def health_ready(request):
    """Readiness endpoint; returns 503 when PostgreSQL is unavailable."""
    try:
        connection.ensure_connection()
    except Exception:
        return Response({
            "application": "NEXO",
            "status": "degraded",
            "database": "unavailable",
            "detail": "Database connection unavailable",
            "timestamp": timezone.now().isoformat(),
        }, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({
        "application": "NEXO",
        "status": "ok",
        "database": "ok",
        "timestamp": timezone.now().isoformat(),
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
    filter_backends = [SearchFilter]
    search_fields = ["name", "publisher", "description"]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            return [IsAdminUser()]
        return [IsAuthenticated()]


class IngestionRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = IngestionRun.objects.select_related("source").all()
    serializer_class = IngestionRunSerializer


class EvidenceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Evidence.objects.select_related("source", "ingestion_run").defer("metadata").all()
    serializer_class = EvidenceSerializer
    filter_backends = [SearchFilter]
    search_fields = ["external_id", "sha256", "source__name"]

    @action(detail=True, methods=["get"], url_path="rastro")
    def rastro(self, request, pk=None):
        from .rastro import montar_rastro

        return Response(montar_rastro(self.get_object()))



class EntityViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Entity.objects.select_related("municipality", "state").prefetch_related("source_evidence").all()
    serializer_class = EntitySerializer
    filter_backends = [SearchFilter]
    search_fields = ["name", "description", "entity_type"]


class EntityIdentifierViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = EntityIdentifier.objects.select_related("entity", "source_evidence").all()
    serializer_class = EntityIdentifierSerializer


class EntityResolutionCandidateViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EntityResolutionCandidateSerializer
    filter_backends = [SearchFilter]
    search_fields = [
        "entity_a__name", "entity_b__name", "identifier_value",
        "issuer", "rationale", "review_note",
    ]

    def get_queryset(self):
        queryset = EntityResolutionCandidate.objects.select_related(
            "entity_a", "entity_b", "evidence_a", "evidence_b", "reviewed_by"
        ).prefetch_related("review_events__reviewer")
        for field in ("status", "identifier_type"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser])
    def review(self, request, pk=None):
        new_status = str(request.data.get("status") or "").strip()
        note = str(request.data.get("note") or "").strip()
        allowed = {
            EntityResolutionCandidate.Status.SAME_ENTITY,
            EntityResolutionCandidate.Status.DISTINCT_ENTITIES,
        }
        if new_status not in allowed:
            return Response(
                {"detail": "Informe status same_entity ou distinct_entities."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not note:
            return Response(
                {"detail": "A justificativa da revisão é obrigatória."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        selected = self.get_object()
        with transaction.atomic():
            candidate = EntityResolutionCandidate.objects.select_for_update().get(pk=selected.pk)
            previous_status = candidate.status
            candidate.status = new_status
            candidate.reviewed_by = request.user
            candidate.reviewed_at = timezone.now()
            candidate.review_note = note
            candidate.save(update_fields=[
                "status", "reviewed_by", "reviewed_at", "review_note", "updated_at",
            ])
            EntityResolutionReviewEvent.objects.create(
                candidate=candidate,
                reviewer=request.user,
                previous_status=previous_status,
                new_status=new_status,
                note=note,
            )
        candidate = self.get_queryset().get(pk=pk)
        return Response(self.get_serializer(candidate).data)


class PublicRoleViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicRoleSerializer
    filter_backends = [SearchFilter]
    search_fields = ["person__name", "organization__name", "role_name", "appointment_type"]

    def get_queryset(self):
        queryset = PublicRole.objects.select_related(
            "person", "organization"
        ).prefetch_related("evidence").all()
        for field in ("category", "status"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        person = self.request.query_params.get("person")
        if person:
            queryset = queryset.filter(person_id=person)
        organization = self.request.query_params.get("organization")
        if organization:
            queryset = queryset.filter(organization_id=organization)
        return queryset


class RelationshipViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Relationship.objects.select_related(
        "source_entity", "target_entity"
    ).prefetch_related("evidence").all()
    serializer_class = RelationshipSerializer
    filter_backends = [SearchFilter]
    search_fields = ["relationship_type", "description", "source_entity__name", "target_entity__name"]



class AnalysisRuleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AnalysisRule.objects.all()
    serializer_class = AnalysisRuleSerializer
    filter_backends = [SearchFilter]
    search_fields = ["key", "name", "purpose"]


class AnalysisRunViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AnalysisRun.objects.select_related("rule").all()
    serializer_class = AnalysisRunSerializer


class AlertViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Alert.objects.select_related(
        "rule", "analysis_run"
    ).prefetch_related(
        "entities", "relationships", "evidence", "review_events__reviewer"
    ).all()
    serializer_class = AlertSerializer
    filter_backends = [SearchFilter]
    search_fields = ["title", "summary", "rationale", "rule__key"]

    @action(detail=True, methods=["get"], url_path="rastro")
    def rastro(self, request, pk=None):
        from .rastro import montar_rastro

        alerta = self.get_object()
        evidencias = alerta.evidence.select_related("source").order_by("-collected_at")[:25]
        return Response({
            "alerta": str(alerta.id),
            "total_evidencias": alerta.evidence.count(),
            "exibidas": len(evidencias),
            "registros": [montar_rastro(e) for e in evidencias],
            "aviso": "Cada registro abaixo é o dado público que originou o alerta. Alerta é sinal para revisão humana, não prova.",
        })

    def get_queryset(self):
        queryset = super().get_queryset()
        for field in ("status", "severity"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        rule = self.request.query_params.get("rule")
        if rule:
            queryset = queryset.filter(rule__key=rule)
        return queryset

    def get_permissions(self):
        if self.action == "review":
            return [IsAdminUser()]
        return super().get_permissions()

    @action(detail=True, methods=["post"], url_path="review")
    def review(self, request, pk=None):
        new_status = request.data.get("status")
        note = str(request.data.get("note", "")).strip()
        allowed = {
            Alert.Status.UNDER_REVIEW,
            Alert.Status.FOLLOW_UP,
            Alert.Status.DISMISSED,
        }
        if new_status not in allowed:
            return Response(
                {"detail": "status deve ser under_review, follow_up ou dismissed."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not note:
            return Response(
                {"detail": "Uma justificativa é obrigatória para registrar a revisão."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            alert = self.get_queryset().select_for_update().get(pk=pk)
            previous_status = alert.status
            alert.status = new_status
            alert.save(update_fields=["status", "updated_at"])
            event = AlertReviewEvent.objects.create(
                alert=alert,
                reviewer=request.user,
                previous_status=previous_status,
                new_status=new_status,
                note=note,
            )
        return Response(
            {
                "alert": AlertSerializer(alert, context=self.get_serializer_context()).data,
                "review_event": AlertReviewEventSerializer(event).data,
            },
            status=status.HTTP_200_OK,
        )


class AlertReviewEventViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AlertReviewEvent.objects.select_related("alert", "reviewer").all()
    serializer_class = AlertReviewEventSerializer



class InvestigationCaseViewSet(viewsets.ModelViewSet):
    serializer_class = InvestigationCaseSerializer
    filter_backends = [SearchFilter]
    search_fields = ["reference", "title", "objective", "hypothesis"]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        queryset = InvestigationCase.objects.select_related(
            "created_by", "assigned_to"
        ).prefetch_related(
            "entities", "relationships", "alerts", "evidence",
            "notes__author", "events__actor",
        )
        if not self.request.user.is_staff:
            queryset = queryset.filter(classification=InvestigationCase.Classification.INTERNAL)
        return queryset

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update"}:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        case = serializer.save(created_by=self.request.user)
        CaseEvent.objects.create(
            case=case,
            actor=self.request.user,
            event_type="case_created",
            details={"reference": case.reference},
        )

    def perform_update(self, serializer):
        instance = serializer.instance
        tracked_fields = (
            "title", "objective", "hypothesis", "scope", "methodology",
            "conclusion", "limitations", "status", "priority", "classification",
        )
        before = {field: getattr(instance, field) for field in tracked_fields}
        before["assigned_to_id"] = str(instance.assigned_to_id or "")
        for relation in ("entities", "relationships", "alerts", "evidence"):
            before[relation] = sorted(str(value) for value in getattr(instance, relation).values_list("id", flat=True))
        case = serializer.save()
        after = {field: getattr(case, field) for field in tracked_fields}
        after["assigned_to_id"] = str(case.assigned_to_id or "")
        for relation in ("entities", "relationships", "alerts", "evidence"):
            after[relation] = sorted(str(value) for value in getattr(case, relation).values_list("id", flat=True))
        changes = {
            key: {"from": before[key], "to": after[key]}
            for key in before if before[key] != after[key]
        }
        if changes:
            CaseEvent.objects.create(
                case=case,
                actor=self.request.user,
                event_type="case_updated",
                details={"changes": changes},
            )


class CaseNoteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = CaseNoteSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = CaseNote.objects.select_related("case", "author")
        if not self.request.user.is_staff:
            queryset = queryset.filter(case__classification=InvestigationCase.Classification.INTERNAL)
        case_id = self.request.query_params.get("case")
        if case_id:
            queryset = queryset.filter(case_id=case_id)
        return queryset

    def get_permissions(self):
        if self.action == "create":
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def perform_create(self, serializer):
        note = serializer.save(author=self.request.user)
        CaseEvent.objects.create(
            case=note.case,
            actor=self.request.user,
            event_type="case_note_added",
            details={"note_id": str(note.id)},
        )


class CaseEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CaseEventSerializer

    def get_queryset(self):
        queryset = CaseEvent.objects.select_related("case", "actor")
        if not self.request.user.is_staff:
            queryset = queryset.filter(case__classification=InvestigationCase.Classification.INTERNAL)
        case_id = self.request.query_params.get("case")
        if case_id:
            queryset = queryset.filter(case_id=case_id)
        return queryset



@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard(request):
    pending_alerts = Alert.objects.filter(status__in=[
        Alert.Status.NEW, Alert.Status.UNDER_REVIEW,
    ])
    visible_cases = InvestigationCase.objects.all()
    if not request.user.is_staff:
        visible_cases = visible_cases.filter(
            classification=InvestigationCase.Classification.INTERNAL
        )
    open_cases = visible_cases.filter(status__in=[
        InvestigationCase.Status.DRAFT,
        InvestigationCase.Status.OPEN,
        InvestigationCase.Status.UNDER_REVIEW,
    ])
    recent_alerts = Alert.objects.select_related(
        "rule", "analysis_run"
    ).prefetch_related(
        "entities", "relationships", "evidence", "review_events__reviewer"
    ).order_by("-created_at")[:5]
    recent_runs = IngestionRun.objects.select_related("source").order_by("-created_at")[:5]
    return Response({
        "generated_at": timezone.now().isoformat(),
        "counts": {
            "sources": Source.objects.count(),
            "active_sources": Source.objects.filter(status=Source.Status.ACTIVE).count(),
            "evidence": Evidence.objects.count(),
            "entities": Entity.objects.count(),
            "relationships": Relationship.objects.count(),
            "public_roles": PublicRole.objects.count(),
            "alerts": Alert.objects.count(),
            "alerts_pending_review": pending_alerts.count(),
            "cases": visible_cases.count(),
            "open_cases": open_cases.count(),
            "ingestion_runs": IngestionRun.objects.count(),
            "failed_ingestion_runs": IngestionRun.objects.filter(status=IngestionRun.Status.FAILED).count(),
        },
        "recent_alerts": AlertSerializer(recent_alerts, many=True).data,
        "recent_ingestion_runs": IngestionRunSerializer(recent_runs, many=True).data,
        "note": (
            "Indicadores calculados sobre registros armazenados no NEXO. "
            "Não representam consulta em tempo real a todas as fontes externas."
        ),
    })
