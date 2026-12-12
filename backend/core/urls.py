from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AlertReviewEventViewSet,
    CaseEventViewSet,
    CaseNoteViewSet,
    InvestigationCaseViewSet,
    AlertViewSet,
    AnalysisRuleViewSet,
    AnalysisRunViewSet,
    EntityIdentifierViewSet,
    EntityViewSet,
    EvidenceViewSet,
    IngestionRunViewSet,
    RelationshipViewSet,
    SourceViewSet,
    dashboard,
    health,
    pncp_contracts,
)

router = DefaultRouter()
router.register("sources", SourceViewSet, basename="source")
router.register("entities", EntityViewSet, basename="entity")
router.register("entity-identifiers", EntityIdentifierViewSet, basename="entity-identifier")
router.register("relationships", RelationshipViewSet, basename="relationship")
router.register("analysis-rules", AnalysisRuleViewSet, basename="analysis-rule")
router.register("analysis-runs", AnalysisRunViewSet, basename="analysis-run")
router.register("alerts", AlertViewSet, basename="alert")
router.register("alert-review-events", AlertReviewEventViewSet, basename="alert-review-event")
router.register("cases", InvestigationCaseViewSet, basename="investigation-case")
router.register("case-notes", CaseNoteViewSet, basename="case-note")
router.register("case-events", CaseEventViewSet, basename="case-event")
router.register("ingestion-runs", IngestionRunViewSet, basename="ingestion-run")
router.register("evidence", EvidenceViewSet, basename="evidence")

urlpatterns = [
    path("health/", health, name="health"),
    path("dashboard/", dashboard, name="dashboard"),
    path("pncp/contracts/", pncp_contracts, name="pncp-contracts"),
    path("", include(router.urls)),
]
