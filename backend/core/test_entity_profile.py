from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Alert, AnalysisRule, AnalysisRun, Entity, Evidence, Relationship, Source


class EntityProfileApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="profile-reader", password="test-pass")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.source = Source.objects.create(name="Fonte oficial de perfil")
        self.evidence = Evidence.objects.create(
            source=self.source,
            external_id="PROFILE-001",
            source_url="https://example.gov.br/registro/1",
            collected_at=timezone.now(),
            sha256="f" * 64,
            metadata={"record": {"id": "PROFILE-001"}},
        )
        self.person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa Perfil")
        self.company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Perfil")
        self.relationship = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="socio_de",
            status=Relationship.Status.OBSERVED,
        )
        self.relationship.evidence.add(self.evidence)
        self.rule = AnalysisRule.objects.create(
            key="profile-test-rule",
            name="Regra de teste",
            purpose="Teste",
            method="Teste",
            limitations="Teste",
        )
        self.analysis_run = AnalysisRun.objects.create(rule=self.rule, status=AnalysisRun.Status.SUCCEEDED)
        self.alert = Alert.objects.create(
            rule=self.rule,
            analysis_run=self.analysis_run,
            title="Alerta de perfil",
            summary="Resumo com base em evidência",
            rationale="Racional de teste",
            limitations="Não representa conclusão.",
            severity=AnalysisRule.Severity.INFO,
        )
        self.alert.entities.add(self.person)
        self.alert.evidence.add(self.evidence)

    def test_profile_returns_relationship_alert_and_evidence(self):
        response = self.client.get(f"/api/entities/{self.person.pk}/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["entity"]["name"], "Pessoa Perfil")
        self.assertEqual(len(response.data["relationships"]), 1)
        self.assertEqual(response.data["relationships"][0]["evidence"][0]["sha256"], "f" * 64)
        self.assertEqual(response.data["alerts"][0]["title"], "Alerta de perfil")
        self.assertEqual(response.data["evidence"][0]["source"], self.source.name)

    def test_profile_excludes_rejected_relationships_and_dismissed_alerts(self):
        rejected = Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="rejeitado",
            status=Relationship.Status.REJECTED,
        )
        rejected.evidence.add(self.evidence)
        self.alert.status = Alert.Status.DISMISSED
        self.alert.save(update_fields=["status", "updated_at"])
        response = self.client.get(f"/api/entities/{self.person.pk}/profile/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["relationships"]), 1)
        self.assertEqual(response.data["alerts"], [])

    def test_profile_requires_authentication_and_active_entity(self):
        anonymous = APIClient().get(f"/api/entities/{self.person.pk}/profile/")
        self.assertEqual(anonymous.status_code, 401)
        self.person.is_active = False
        self.person.save(update_fields=["is_active"])
        response = self.client.get(f"/api/entities/{self.person.pk}/profile/")
        self.assertEqual(response.status_code, 404)
