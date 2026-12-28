from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, Evidence, Source


CNPJ = "12345678000190"


class CeisPncpTests(TestCase):
    def setUp(self):
        self.ceis = Source.objects.create(name="Portal da Transparência — CEIS")
        self.pncp = Source.objects.create(name="Portal Nacional de Contratações Públicas (PNCP)")
        self.now = timezone.now()
        self.n = 0

    def _ev(self, source, record):
        self.n += 1
        return Evidence.objects.create(
            source=source, external_id=f"E{self.n}", collected_at=self.now,
            sha256=f"{self.n:064d}", metadata={"record": record},
        )

    def sanction(self, start, end, cnpj=CNPJ):
        return self._ev(self.ceis, {
            "pessoa": {"nome": "Empresa X", "cnpj": cnpj},
            "data_inicio_sancao": start, "data_fim_sancao": end,
            "tipo_sancao": {"descricao": "Impedimento"},
        })

    def contract(self, control, signed, end="", cnpj=CNPJ, tipo="PJ"):
        return self._ev(self.pncp, {
            "numeroControlePNCP": control, "tipoPessoa": tipo, "niFornecedor": cnpj,
            "nomeRazaoSocialFornecedor": "Empresa X", "dataAssinatura": signed,
            "dataVigenciaFim": end, "valorGlobal": 1000,
            "orgaoEntidade": {"cnpj": "11111111000111", "razaoSocial": "Órgão A"},
        })

    def run_rule(self):
        call_command("analisar_sancionados_ceis_pncp")

    def test_contract_inside_sanction_is_medium_and_links_both_records(self):
        s = self.sanction("01/01/2026", "31/12/2026")
        c = self.contract("C1", "2026-06-10")
        self.run_rule()
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "medium")
        self.assertEqual(set(alert.evidence.all()), {s, c})
        self.assertNotIn("suspeit", (alert.summary + alert.rationale).lower())

    def test_open_ended_sanction_counts_as_current(self):
        self.sanction("01/01/2026", "")
        self.contract("C1", "2026-06-10")
        self.run_rule()
        self.assertEqual(Alert.objects.get().severity, "medium")

    def test_contract_after_sanction_end_has_no_alert(self):
        self.sanction("01/01/2025", "31/12/2025")
        self.contract("C1", "2026-06-10")
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 0)

    def test_contract_before_sanction_without_overlap_has_no_alert(self):
        self.sanction("01/06/2026", "")
        self.contract("C1", "2026-01-10", end="2026-03-01")
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 0)

    def test_contract_before_sanction_but_running_is_low(self):
        self.sanction("01/06/2026", "")
        self.contract("C1", "2026-01-10", end="2026-12-01")
        self.run_rule()
        self.assertEqual(Alert.objects.get().severity, "low")

    def test_missing_dates_is_info(self):
        self.sanction("", "")
        self.contract("C1", "2026-01-10")
        self.run_rule()
        self.assertEqual(Alert.objects.get().severity, "info")

    def test_other_cnpj_and_personal_suppliers_ignored(self):
        self.sanction("01/01/2026", "")
        self.contract("C1", "2026-06-10", cnpj="99999999000199")
        self.contract("C2", "2026-06-10", tipo="PF")
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 0)

    def test_idempotent_and_deduplicates_contract(self):
        self.sanction("01/01/2026", "")
        self.contract("C1", "2026-06-10")
        self.contract("C1", "2026-06-10")
        self.run_rule()
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 1)
