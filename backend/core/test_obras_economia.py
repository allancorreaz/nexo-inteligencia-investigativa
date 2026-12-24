import hashlib
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from core.evidence_storage import archive_evidence_payload, canonical_json_bytes, strip_raw_payload
from core.models import Evidence, PublicWork, Source, WorkSignal
from core.obras import build_dossier, evaluate_work, work_score
from core.quota import QuotaExceeded, assert_budget, quota_status, source_limit


class EconomiaTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="Fonte teste")

    def test_payload_bruto_nao_fica_no_banco(self):
        record = {"objeto": "obra", "valor": 1000, "detalhe": "x" * 500}
        content = canonical_json_bytes(record)
        evidence = Evidence.objects.create(
            source=self.source, external_id="1", source_url="https://pncp.gov.br",
            collected_at=timezone.now(), sha256=hashlib.sha256(content).hexdigest(),
            metadata={"record": record})
        archive_evidence_payload(evidence, content)
        evidence.refresh_from_db()
        self.assertNotIn("record", evidence.metadata)
        self.assertNotIn("_archive_payload", evidence.metadata)
        self.assertEqual(evidence.metadata["_archive"]["backend"], "source-reproducible")
        self.assertTrue(evidence.storage_key.startswith("source:"))

    def test_strip_raw_payload(self):
        metadata, removed = strip_raw_payload({"record": {"a": 1}, "keep": 2})
        self.assertEqual(metadata, {"keep": 2})
        self.assertGreater(removed, 0)

    @override_settings(NEXO_DB_BUDGET_MB=1, NEXO_DB_STOP_PERCENT=85)
    def test_freio_de_cota(self):
        status = quota_status(size_bytes=900 * 1024)
        self.assertEqual(status["level"], "stop")
        with self.assertRaises(QuotaExceeded):
            assert_budget(size_bytes=900 * 1024)

    def test_limite_por_fonte(self):
        self.assertLessEqual(source_limit(999999), 5000)


class ObrasTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="PNCP obras")
        self.work = PublicWork.objects.create(
            source=self.source, external_id="obra-1", title="Construção de escola",
            agency_name="Prefeitura X", company_name="Construtora Y",
            company_cnpj="12345678000190", municipality_name="Cidade", state_abbreviation="RJ",
            status=PublicWork.Status.STOPPED, procurement_type="Dispensa",
            contracted_value=Decimal("1000000"), paid_value=Decimal("900000"),
            amendments_value=Decimal("400000"), amendments_count=4,
            planned_end_at=date.today() - timedelta(days=400),
            physical_progress_percent=Decimal("30"),
            source_url="https://pncp.gov.br/app/contratos/obra-1")

    def test_regras_explicaveis(self):
        signals = evaluate_work(self.work, sanctioned_cnpjs={"12345678000190"},
                                agency_company_works=6)
        keys = {s[0] for s in signals}
        self.assertTrue({"obra_paralisada", "atraso", "muitos_aditivos", "aditivos_valor",
                         "pago_vs_fisico", "empresa_sancionada", "sem_licitacao",
                         "concentracao"} <= keys)
        self.assertLessEqual(work_score(signals), 100)

    def test_dossie_sem_acusacao(self):
        WorkSignal.objects.create(work=self.work, rule_key="atraso", title="Atraso",
                                  explanation="Prazo vencido.", score=20, fingerprint="a" * 64)
        dossier = build_dossier(self.work, self.work.signals.all())
        self.assertIn("Não prova crime", dossier)
        self.assertIn("pncp.gov.br", dossier)

    def test_api_obras_e_casos(self):
        user = get_user_model().objects.create_user("allan", password="x")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")
        WorkSignal.objects.create(work=self.work, rule_key="atraso", title="Atraso",
                                  explanation="Prazo vencido.", score=20, fingerprint="b" * 64)
        response = client.get("/api/obras/?uf=RJ&score_min=10")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 1)
        response = client.get("/api/casos-investigaveis/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totals"]["obras"], 1)
        response = client.get(f"/api/obras/{self.work.id}/dossie/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Dossiê NEXO", response.content.decode())
