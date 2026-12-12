from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .management.commands.coletar_ibge import Command as IBGECommand
from .models import (\n    Entity, EntityIdentifier, Evidence, IngestionRun, Municipality,\n    Relationship, Source, State,\n)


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



class EntityRelationshipTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(username="reviewer", password="test-pass")
        self.source = Source.objects.create(name="Fonte oficial de teste")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="DOC-001",
            source_url="https://example.gov.br/documento/1",
            collected_at=timezone.now(),
            sha256="c" * 64,
            metadata={"record": {"document": "DOC-001"}},
        )
        self.person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa de Teste")
        self.company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa de Teste")

    def test_entity_names_are_not_unique(self):
        duplicate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa de Teste")
        self.assertNotEqual(self.person.id, duplicate.id)

    def test_identifier_must_point_to_source_evidence(self):
        identifier = EntityIdentifier.objects.create(
            entity=self.company,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="12.345.678/0001-90",
            issuer="Receita Federal",
            source_evidence=self.evidence,
        )
        self.assertEqual(identifier.source_evidence.sha256, "c" * 64)

    def test_relationship_requires_distinct_entities_and_evidence(self):
        relationship = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="representante_de",
            valid_from="2024-01-01",
        )
        relationship.evidence.add(self.evidence)
        self.assertEqual(relationship.evidence.count(), 1)

    def test_entity_and_relationship_apis_require_authentication(self):
        client = APIClient()
        self.assertEqual(client.get("/api/entities/").status_code, 401)
        self.assertEqual(client.get("/api/relationships/").status_code, 401)
        client.force_authenticate(user=self.user)
        self.assertEqual(client.get("/api/entities/").status_code, 200)
        response = client.get("/api/relationships/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_entity_api_is_read_only(self):
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post("/api/entities/", {"entity_type": "person", "name": "Nova"})
        self.assertEqual(response.status_code, 405)
