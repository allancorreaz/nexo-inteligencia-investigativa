from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .case_report_views import _evidence_text
from .models import Entity, Evidence, InvestigationCase, Relationship, Source


class InvestigationDossierPdfTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(username="dossier-admin", password="test-pass", is_staff=True)
        self.reader = user_model.objects.create_user(username="dossier-reader", password="test-pass")
        self.source = Source.objects.create(name="Fonte do dossiê")
        self.evidence = Evidence.objects.create(
            source=self.source,
            external_id="DOSSIER-001",
            source_url="https://example.gov.br/documento/1",
            collected_at=timezone.now(),
            sha256="d" * 64,
            metadata={"record": {"public": True}},
        )
        self.entity = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Dossiê")
        self.case = InvestigationCase.objects.create(
            title="Investigação demonstrativa",
            objective="Verificar registros públicos associados a contratos.",
            hypothesis="Hipótese ainda não confirmada.",
            scope="Contratos públicos publicados.",
            methodology="Cruzamento documental de fontes oficiais.",
            limitations="Amostra parcial; não representa conclusão.",
            created_by=self.reader,
        )
        self.case.entities.add(self.entity)
        self.case.evidence.add(self.evidence)

    def test_authenticated_user_can_download_pdf_for_internal_case(self):
        client = APIClient()
        client.force_authenticate(user=self.reader)
        response = client.get(f"/api/cases/{self.case.pk}/report/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("private, no-store", response["Cache-Control"])
        content = b"".join(response.streaming_content)
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertIn(b"attachment", response["Content-Disposition"].encode("utf-8"))

    def test_restricted_case_is_hidden_from_non_staff(self):
        self.case.classification = InvestigationCase.Classification.RESTRICTED
        self.case.save(update_fields=["classification", "updated_at"])
        client = APIClient()
        client.force_authenticate(user=self.reader)
        response = client.get(f"/api/cases/{self.case.pk}/report/")
        self.assertEqual(response.status_code, 404)

    def test_staff_can_download_restricted_case(self):
        self.case.classification = InvestigationCase.Classification.RESTRICTED
        self.case.save(update_fields=["classification", "updated_at"])
        client = APIClient()
        client.force_authenticate(user=self.staff)
        response = client.get(f"/api/cases/{self.case.pk}/report/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")


    def test_evidence_summary_includes_only_allowlisted_public_fields(self):
        self.evidence.metadata = {
            "record": {
                "nome_contraparte": "Empresa Doadora",
                "valor": "1500.00",
                "cpf": "12345678900",
                "ds_cor_raca": "não armazenar",
            }
        }
        summary = _evidence_text(self.evidence)
        self.assertIn("Empresa Doadora", summary)
        self.assertIn("1500.00", summary)
        self.assertNotIn("12345678900", summary)
        self.assertNotIn("não armazenar", summary)

    def test_download_requires_authentication(self):
        response = APIClient().get(f"/api/cases/{self.case.pk}/report/")
        self.assertEqual(response.status_code, 401)
