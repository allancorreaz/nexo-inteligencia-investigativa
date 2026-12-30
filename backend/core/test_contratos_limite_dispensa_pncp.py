from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, Evidence, Source


class LimiteDispensaTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="Portal Nacional de Contratações Públicas (PNCP)")
        self.n = 0

    def add(self, value, supplier="12345678000190", agency="11111111000111", year="2026", cat=2, tipo="PJ", control=None):
        self.n += 1
        return Evidence.objects.create(
            source=self.source, external_id=f"E{self.n}", collected_at=timezone.now(), sha256=f"{self.n:064d}",
            metadata={"record": {
                "numeroControlePNCP": control or f"C{self.n}", "tipoPessoa": tipo, "niFornecedor": supplier,
                "nomeRazaoSocialFornecedor": "Fornecedor X", "valorInicial": value, "dataAssinatura": f"{year}-03-01",
                "categoriaProcesso": {"id": cat, "nome": "x"},
                "orgaoEntidade": {"cnpj": agency, "razaoSocial": "Órgão A"},
            }})

    def run_rule(self, **kw):
        call_command("analisar_contratos_limite_dispensa_pncp", **kw)

    def test_three_just_below_limit_creates_low_alert(self):
        evs = [self.add(v) for v in (60000, 62000, 65000)]
        self.run_rule()
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "low")
        self.assertEqual(set(alert.evidence.all()), set(evs))
        self.assertNotIn("suspeit", (alert.summary + alert.rationale).lower())

    def test_two_contracts_or_value_at_or_above_limit_do_not_alert(self):
        self.add(60000); self.add(62000); self.add(65492.11); self.add(70000)
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 0)

    def test_engineering_uses_inciso_i_limit(self):
        for v in (120000, 125000, 130000):
            self.add(v, cat=7)
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 1)

    def test_other_year_other_agency_and_pf_ignored(self):
        for v in (60000, 62000, 64000):
            self.add(v, year="2025")
        self.add(60000, agency="22222222000122"); self.add(61000, tipo="PF"); self.add(62000, supplier="99999999000199")
        self.run_rule()
        self.assertEqual(Alert.objects.count(), 0)

    def test_idempotent_and_dedupes_control_number(self):
        self.add(60000, control="A"); self.add(60000, control="A"); self.add(62000); self.add(64000)
        self.run_rule(); self.run_rule()
        self.assertEqual(Alert.objects.count(), 1)
