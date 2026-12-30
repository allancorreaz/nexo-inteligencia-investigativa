from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from .ai_views import ai_assistant
from .auth import CurrentUserView, LegalAcceptView, LogoutView
from .case_report_views import investigation_case_report
from .evidence_views import download_evidence_archive
from .entity_profile_views import entity_profile
from .graph_views import entity_graph
from .obras_views import casos_investigaveis, obra_detail, obra_dossie, obras_list
from .first_admin_views import FirstAdminSetupView
from .stats_views import stats_overview
from .views import (
    AlertReviewEventViewSet,
    CaseEventViewSet,
    CaseNoteViewSet,
    InvestigationCaseViewSet,
    AlertViewSet,
    AnalysisRuleViewSet,
    AnalysisRunViewSet,
    EntityIdentifierViewSet,
    EntityResolutionCandidateViewSet,
    EntityViewSet,
    EvidenceViewSet,
    IngestionRunViewSet,
    PublicRoleViewSet,
    RelationshipViewSet,
    SourceViewSet,
    dashboard,
    health,
    health_ready,
    pncp_contracts,
)

router = DefaultRouter()
router.register("sources", SourceViewSet, basename="source")
router.register("entities", EntityViewSet, basename="entity")
router.register("entity-identifiers", EntityIdentifierViewSet, basename="entity-identifier")
router.register("entity-resolution-candidates", EntityResolutionCandidateViewSet, basename="entity-resolution-candidate")
router.register("relationships", RelationshipViewSet, basename="relationship")
router.register("public-roles", PublicRoleViewSet, basename="public-role")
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
    path("health/ready/", health_ready, name="health-ready"),
    path("auth/token/", obtain_auth_token, name="api-token-auth"),
    path("auth/first-admin/", FirstAdminSetupView.as_view(), name="api-first-admin-setup"),
    path("auth/me/", CurrentUserView.as_view(), name="api-current-user"),
    path("auth/logout/", LogoutView.as_view(), name="api-token-logout"),
    path("auth/legal-accept/", LegalAcceptView.as_view(), name="api-legal-accept"),
    path("dashboard/", dashboard, name="dashboard"),
    path("stats/overview/", stats_overview, name="stats-overview"),
    path("ai/assistant/", ai_assistant, name="ai-assistant"),
    path("cases/<uuid:case_id>/report/", investigation_case_report, name="case-report"),
    path("evidence/<uuid:evidence_id>/download/", download_evidence_archive, name="evidence-download"),
    path("entities/<uuid:entity_id>/profile/", entity_profile, name="entity-profile"),
    path("entities/<uuid:entity_id>/graph/", entity_graph, name="entity-graph"),
    path("pncp/contracts/", pncp_contracts, name="pncp-contracts"),
    path("obras/", obras_list, name="obras-list"),
    path("obras/<uuid:work_id>/", obra_detail, name="obra-detail"),
    path("obras/<uuid:work_id>/dossie/", obra_dossie, name="obra-dossie"),
    path("casos-investigaveis/", casos_investigaveis, name="casos-investigaveis"),
    path("", include(router.urls)),
]
