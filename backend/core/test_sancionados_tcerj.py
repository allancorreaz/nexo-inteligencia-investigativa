import hashlib
import io

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.management.commands.analisar_sancionados_tcerj import (
    extract_supplier_cnpjs,
    normalize_cnpj_digits,
)
from core.models import Alert, Evidence, Source


CNPJ = "12345678000190"
CNPJ_FORMATTED = "12.345.678/0001-90"


def make_evidence(source, metadata, external_id="1"):
    digest = hashlib.sha256(
        f"{source.name}:{external_id}".encode("utf-8")
    ).hexdigest()
    return Evidence.objects.create(
        source=source,
        external_id=external_id,
        collected_at=timezone.now(),
        sha256=digest,
        metadata=metadata,
    )


class SancionadosTcerjTests(TestCase):
    def setUp(self):
        self.ceis = Source.objects.create(name="Portal da Transparência — CEIS")
        self.tcerj = Source.objects.create(name="TCE-RJ — API de Dados Abertos")

    def sanction_evidence(self, cnpj=CNPJ_FORMATTED):
        return make_evidence(self.ceis, {
            "record": {
                "id": "42",
                "data_inicio_sancao": "01/01/2026",
                "data_fim_sancao": "01/01/2028",
                "tipo_sancao": {"descricao": "Impedimento de licitar"},
                "pessoa": {"nome": "Empresa Exemplo LTDA", "tipo": "JURIDICA", "cnpj": cnpj},
            },
            "source_context": {"registry": "CEIS"},
        }, external_id="CEIS:42")

    def tcerj_evidence(self, supplier_cnpj=CNPJ, endpoint="contratos_estado"):
        return make_evidence(self.tcerj, {
            "record": {
                "numero_contrato": "001/2026",
                "orgao": "Secretaria Exemplo",
                "cnpj_orgao": "99999999000199",
                "fornecedor": {"nome": "Empresa Exemplo LTDA", "cnpj": supplier_cnpj},
                "valor_contrato": "150000.00",
                "data_assinatura": "2026-06-01",
            },
            "endpoint": endpoint,
        }, external_id="CTR-1")

    def run_command(self):
        out = io.StringIO()
        call_command("analisar_sancionados_tcerj", stdout=out)
        return out.getvalue()

    def test_positive_match_creates_high_severity_alert(self):
        sanction = self.sanction_evidence()
        tcerj = self.tcerj_evidence()
        output = self.run_command()
        self.assertEqual(Alert.objects.count(), 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "high")
        self.assertIn("revisar", alert.title)
        self.assertIn(CNPJ_FORMATTED, alert.summary)
        self.assertIn("Não é prova de corrupção", alert.limitations)
        self.assertEqual(
            set(alert.evidence.values_list("id", flat=True)),
            {sanction.id, tcerj.id},
        )
        self.assertIn("novos alertas: 1", output)

    def test_no_match_creates_no_alert(self):
        self.sanction_evidence()
        self.tcerj_evidence(supplier_cnpj="98765432000110")
        output = self.run_command()
        self.assertEqual(Alert.objects.count(), 0)
        self.assertIn("cruzamentos: 0", output)

    def test_agency_cnpj_alone_does_not_match(self):
        # CNPJ do órgão sancionado não pode gerar alerta de fornecedor.
        self.sanction_evidence(cnpj="99.999.999/0001-99")
        self.tcerj_evidence(supplier_cnpj="98765432000110")
        self.run_command()
        self.assertEqual(Alert.objects.count(), 0)

    def test_idempotent_second_run(self):
        self.sanction_evidence()
        self.tcerj_evidence(endpoint="compras_diretas_estado")
        self.run_command()
        output = self.run_command()
        self.assertEqual(Alert.objects.count(), 1)
        self.assertIn("novos alertas: 0", output)

    def test_helpers(self):
        self.assertEqual(normalize_cnpj_digits(CNPJ_FORMATTED), CNPJ)
        self.assertEqual(normalize_cnpj_digits("123"), "")
        self.assertEqual(
            extract_supplier_cnpjs({"documento_fornecedor": CNPJ_FORMATTED}),
            {CNPJ},
        )
        self.assertEqual(
            extract_supplier_cnpjs({"cnpj_orgao": CNPJ_FORMATTED}), set(),
        )
