from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (\n    EntityIdentifierViewSet, EntityViewSet, EvidenceViewSet,\n    IngestionRunViewSet, RelationshipViewSet, SourceViewSet, health, pncp_contracts,\n)

router = DefaultRouter()
router.register("sources", SourceViewSet, basename="source")\nrouter.register("entities", EntityViewSet, basename="entity")\nrouter.register("entity-identifiers", EntityIdentifierViewSet, basename="entity-identifier")\nrouter.register("relationships", RelationshipViewSet, basename="relationship")
router.register("ingestion-runs", IngestionRunViewSet, basename="ingestion-run")
router.register("evidence", EvidenceViewSet, basename="evidence")

urlpatterns = [
    path("health/", health, name="health"),
    path("pncp/contracts/", pncp_contracts, name="pncp-contracts"),
    path("", include(router.urls)),
]
