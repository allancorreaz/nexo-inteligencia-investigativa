from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, Entity, Evidence, Relationship, Source


class ParliamentaryQuotaPNCPAnalysisTests(TestCase):
    def setUp(self):
        self.camara = Source.objects.create(name="Câmara — Cota Parlamentar")
        self.pncp = Source.objects.create(name="PNCP")
        self.qsa = Source.objects.create(name="RFB QSA")
        self.now = timezone.now()

    def evidence(self, source, key, year=None):
        record = {"id": key}
        if year:
            record["ano"] = year
        return Evidence.objects.create(
            source=source,
            external_id=key,
            collected_at=self.now,
            sha256=(key.encode("utf-8").hex() + "0" * 64)[:64],
            metadata={"record": record},
        )

    def relation(self, source, target, kind, evidence):
        relation = Relationship.objects.create(
            source_entity=source,
            target_entity=target,
            relationship_type=kind,
            status=Relationship.Status.OBSERVED,
            description="Relação de teste.",
        )
        if evidence:
            relation.evidence.add(evidence)
        return relation

    def create_overlap(self):
        deputy = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Deputado Exemplo")
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor Parlamentar")
        contract = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato PNCP")
        agency = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão Público")
        expense_evidence = self.evidence(self.camara, "CD-EXPENSE", 2026)
        contract_evidence = self.evidence(self.pncp, "PNCP-CONTRACT")
        self.relation(deputy, company, "despesa_parlamentar_com", expense_evidence)
        self.relation(company, contract, "fornecedor_em", contract_evidence)
        self.relation(agency, contract, "orgao_contratante_de", contract_evidence)
        return deputy, company, contract, agency

    def test_creates_alert_for_parliamentary_expense_supplier_with_pncp_contract(self):
        deputy, company, contract, agency = self.create_overlap()
        call_command("analisar_cota_pncp", ano=2026, limite_relacoes=100)
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "info")
        self.assertEqual(alert.entities.count(), 4)
        self.assertEqual(alert.relationships.count(), 3)
        self.assertEqual(alert.evidence.count(), 2)
        self.assertIn(deputy.name, alert.rationale)
        self.assertIn(company.name, alert.rationale)

    def test_analysis_is_idempotent(self):
        self.create_overlap()
        call_command("analisar_cota_pncp", limite_relacoes=100)
        call_command("analisar_cota_pncp", limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 1)

    def test_year_filter_excludes_other_year_expenses(self):
        self.create_overlap()
        call_command("analisar_cota_pncp", ano=2024, limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)

    def test_supplier_without_company_cnpj_is_not_auto_linked(self):
        person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Fornecedor PF")
        deputy = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Deputado")
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa PNCP")
        contract = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato")
        expense_evidence = self.evidence(self.camara, "CD-PF-EXPENSE", 2026)
        contract_evidence = self.evidence(self.pncp, "PNCP-PF-TEST")
        self.relation(deputy, person, "despesa_parlamentar_com", expense_evidence)
        self.relation(company, contract, "fornecedor_em", contract_evidence)
        call_command("analisar_cota_pncp", limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)
