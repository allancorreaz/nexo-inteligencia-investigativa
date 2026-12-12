from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, AnalysisRun, Entity, Evidence, Relationship, Source


SOURCE_NAME = "Portal Nacional de Contratações Públicas (PNCP)"


class PNCPSupplierNetworkAnalysisTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name=SOURCE_NAME)
        self.now = timezone.now()

    def add_contract(self, control, agency_cnpj, tipo_pessoa="PJ"):
        record = {
            "numeroControlePNCP": control,
            "tipoPessoa": tipo_pessoa,
            "niFornecedor": "12345678000190",
            "nomeRazaoSocialFornecedor": "Fornecedor Rede Ltda.",
            "orgaoEntidade": {
                "cnpj": agency_cnpj,
                "razaoSocial": f"Órgão {agency_cnpj[-2:]}",
            },
        }
        return Evidence.objects.create(
            source=self.source,
            external_id=control,
            collected_at=self.now,
            sha256=(control.encode("utf-8").hex() + "0" * 64)[:64],
            metadata={"record": record},
        )

    def test_creates_informational_alert_for_supplier_in_multiple_agencies(self):
        self.add_contract("PNCP-001", "11111111000111")
        self.add_contract("PNCP-002", "22222222000122")
        self.add_contract("PNCP-003", "22222222000122")

        call_command("analisar_rede_fornecedores_pncp", minimo_orgaos=2, limite_registros=100)

        self.assertEqual(Alert.objects.count(), 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "info")
        self.assertEqual(alert.evidence.count(), 3)
        self.assertEqual(alert.entities.count(), 3)
        self.assertEqual(alert.relationships.count(), 2)
        self.assertEqual(AnalysisRun.objects.count(), 1)

    def test_rerun_is_idempotent_for_same_contract_set(self):
        self.add_contract("PNCP-101", "11111111000111")
        self.add_contract("PNCP-102", "22222222000122")
        call_command("analisar_rede_fornecedores_pncp", minimo_orgaos=2, limite_registros=100)
        call_command("analisar_rede_fornecedores_pncp", minimo_orgaos=2, limite_registros=100)
        self.assertEqual(Alert.objects.count(), 1)
        self.assertEqual(Relationship.objects.count(), 2)

    def test_personal_suppliers_are_not_grouped(self):
        self.add_contract("PNCP-201", "11111111000111", tipo_pessoa="PF")
        self.add_contract("PNCP-202", "22222222000122", tipo_pessoa="PF")
        call_command("analisar_rede_fornecedores_pncp", minimo_orgaos=2, limite_registros=100)
        self.assertEqual(Alert.objects.count(), 0)
        self.assertEqual(Entity.objects.count(), 0)
