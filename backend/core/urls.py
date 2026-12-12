from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import EvidenceViewSet, IngestionRunViewSet, SourceViewSet, health, pncp_contracts

router = DefaultRouter()
router.register("sources", SourceViewSet, basename="source")
router.register("ingestion-runs", IngestionRunViewSet, basename="ingestion-run")
router.register("evidence", EvidenceViewSet, basename="evidence")

urlpatterns = [
    path("health/", health, name="health"),
    path("pncp/contracts/", pncp_contracts, name="pncp-contracts"),
    path("", include(router.urls)),
]
