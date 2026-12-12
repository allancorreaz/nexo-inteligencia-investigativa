from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .management.commands.coletar_ibge import Command as IBGECommand
from .models import Evidence, IngestionRun, Municipality, Source, State


class HealthEndpointTests(TestCase):
    def test_health_reports_application_and_database(self):
        response = APIClient().get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["application"], "NEXO")
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")


class DataApiPermissionTests(TestCase):
    def test_sources_require_authentication(self):
        self.assertEqual(APIClient().get("/api/sources/").status_code, 401)

    def test_evidence_requires_authentication(self):
        self.assertEqual(APIClient().get("/api/evidence/").status_code, 401)


class TerritoryModelTests(TestCase):
    def test_municipality_is_related_to_state(self):
        state = State.objects.create(ibge_id=33, name="Rio de Janeiro", abbreviation="RJ", region="Sudeste")
        municipality = Municipality.objects.create(ibge_id=3304557, name="Rio de Janeiro", state=state)
        self.assertEqual(municipality.state.abbreviation, "RJ")
        self.assertEqual(str(municipality), "Rio de Janeiro/RJ")

    def test_ibge_collector_resolves_current_locality_schema(self):
        item = {
            "regiao-imediata": {
                "nome": "Rio de Janeiro",
                "regiao-intermediaria": {
                    "nome": "Rio de Janeiro",
                    "UF": {"id": 33, "sigla": "RJ"},
                },
            },
        }
        self.assertEqual(IBGECommand().extract_geography(item), (33, "Rio de Janeiro", "Rio de Janeiro"))


class EvidenceIntegrityTests(TestCase):
    def test_same_hash_cannot_be_registered_twice_for_one_source(self):
        source = Source.objects.create(name="Fonte de teste")
        run = IngestionRun.objects.create(source=source)
        Evidence.objects.create(source=source, ingestion_run=run, collected_at=timezone.now(), sha256="a" * 64)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Evidence.objects.create(source=source, ingestion_run=run, collected_at=timezone.now(), sha256="a" * 64)


class PNCPReadOnlyEndpointTests(TestCase):
    def test_contract_endpoint_returns_only_ingested_pncp_evidence(self):
        source = Source.objects.create(name="Portal Nacional de Contratações Públicas (PNCP)")
        run = IngestionRun.objects.create(source=source)
        Evidence.objects.create(
            source=source, ingestion_run=run, external_id="PNCP-1",
            source_url="https://pncp.gov.br/api/consulta/v1/contratos",
            collected_at=timezone.now(), sha256="b" * 64,
            metadata={"record": {"numeroControlePNCP": "PNCP-1"}},
        )
        response = APIClient().get("/api/pncp/contracts/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["record"]["numeroControlePNCP"], "PNCP-1")
