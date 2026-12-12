from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

from .models import Entity, Evidence, IngestionRun, Relationship, Source


class EntityGraphApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="graph-reader", password="test-pass")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.source = Source.objects.create(name="Fonte oficial de teste")
        self.run = IngestionRun.objects.create(source=self.source)
        self.evidence = Evidence.objects.create(
            source=self.source,
            ingestion_run=self.run,
            external_id="GRAPH-001",
            source_url="https://example.gov.br/registro/1",
            collected_at=timezone.now(),
            sha256="e" * 64,
            metadata={"record": {"id": "GRAPH-001"}},
        )
        self.person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa A")
        self.company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa B")
        self.agency = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão C")
        self.relation = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="socio_de",
            description="Participação publicada em fonte oficial.",
            status=Relationship.Status.OBSERVED,
        )
        self.relation.evidence.add(self.evidence)
        self.second_relation = Relationship.objects.create(
            source_entity=self.company,
            target_entity=self.agency,
            relationship_type="contratado_por",
            status=Relationship.Status.REVIEWED,
        )
        self.second_relation.evidence.add(self.evidence)

    def test_graph_returns_bidirectional_neighborhood_and_evidence(self):
        response = self.client.get(f"/api/entities/{self.person.pk}/graph/?depth=2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["node_count"], 3)
        self.assertEqual(response.data["edge_count"], 2)
        self.assertEqual(response.data["edges"][0]["evidence"][0]["sha256"], "e" * 64)
        self.assertIn("não comprova causalidade", response.data["methodology"])

    def test_graph_excludes_rejected_relationships(self):
        rejected = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.agency,
            relationship_type="relacao_rejeitada",
            status=Relationship.Status.REJECTED,
        )
        rejected.evidence.add(self.evidence)
        response = self.client.get(f"/api/entities/{self.person.pk}/graph/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["node_count"], 2)
        self.assertEqual(response.data["edge_count"], 1)

    def test_graph_is_authenticated_and_bounded(self):
        anonymous = APIClient().get(f"/api/entities/{self.person.pk}/graph/")
        self.assertEqual(anonymous.status_code, 401)
        too_deep = self.client.get(f"/api/entities/{self.person.pk}/graph/?depth=4")
        self.assertEqual(too_deep.status_code, 400)
        too_many = self.client.get(f"/api/entities/{self.person.pk}/graph/?max_nodes=201")
        self.assertEqual(too_many.status_code, 400)

    def test_graph_excludes_relationships_without_evidence(self):
        Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.agency,
            relationship_type="sem_evidencia",
            status=Relationship.Status.OBSERVED,
        )
        response = self.client.get(f"/api/entities/{self.person.pk}/graph/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["node_count"], 2)
        self.assertEqual(response.data["edge_count"], 1)

    def test_graph_marks_truncation_when_node_limit_is_reached(self):
        response = self.client.get(f"/api/entities/{self.person.pk}/graph/?depth=2&max_nodes=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["node_count"], 1)
        self.assertTrue(response.data["truncated"])

    def test_graph_returns_404_for_unknown_entity(self):
        response = self.client.get("/api/entities/00000000-0000-0000-0000-000000000000/graph/")
        self.assertEqual(response.status_code, 404)
