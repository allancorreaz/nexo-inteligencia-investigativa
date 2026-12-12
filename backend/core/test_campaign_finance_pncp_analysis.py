from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, Entity, Evidence, Relationship, Source


class CampaignFinancePNCPAnalysisTests(TestCase):
    def setUp(self):
        self.tse = Source.objects.create(name="TSE — receitas")
        self.pncp = Source.objects.create(name="PNCP")
        self.qsa = Source.objects.create(name="RFB QSA")
        self.now = timezone.now()

    def evidence(self, source, key, year=None):
        metadata = {"record": {"id": key}}
        if year:
            metadata["record"]["ano"] = year
        return Evidence.objects.create(
            source=source,
            external_id=key,
            collected_at=self.now,
            sha256=(key.encode("utf-8").hex() + "0" * 64)[:64],
            metadata=metadata,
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

    def create_direct_overlap(self):
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Doadora e Fornecedora")
        candidate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Candidata")
        contract = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato Público")
        agency = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão Público")
        donation_evidence = self.evidence(self.tse, "TSE-DONATION", 2026)
        contract_evidence = self.evidence(self.pncp, "PNCP-CONTRACT")
        self.relation(company, candidate, "doou_para", donation_evidence)
        self.relation(company, contract, "fornecedor_em", contract_evidence)
        self.relation(agency, contract, "orgao_contratante_de", contract_evidence)
        return company, candidate, contract, agency

    def test_creates_informational_alert_for_company_donor_and_public_supplier(self):
        company, candidate, contract, agency = self.create_direct_overlap()
        call_command("analisar_financiamento_pncp", minimo_doacoes=1, minimo_contratos=1, limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "info")
        self.assertEqual(alert.entities.count(), 4)
        self.assertEqual(alert.relationships.count(), 3)
        self.assertEqual(alert.evidence.count(), 2)
        self.assertIn(company.name, alert.rationale)
        self.assertIn(candidate.name, alert.rationale)

    def test_analysis_is_idempotent(self):
        self.create_direct_overlap()
        call_command("analisar_financiamento_pncp", limite_relacoes=100)
        call_command("analisar_financiamento_pncp", limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 1)

    def test_optional_election_year_filters_donation_evidence(self):
        self.create_direct_overlap()
        call_command("analisar_financiamento_pncp", ano_eleitoral=2024, limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)


    def test_campaign_service_provider_also_linked_to_pncp_contract_is_detected(self):
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Prestador de Campanha")
        candidate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Candidato")
        contract = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato Público")
        agency = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão Público")
        campaign_evidence = self.evidence(self.tse, "TSE-CAMPAIGN-EXPENSE", 2026)
        contract_evidence = self.evidence(self.pncp, "PNCP-CAMPAIGN-EXPENSE")
        self.relation(company, candidate, "forneceu_para_campanha", campaign_evidence)
        self.relation(company, contract, "fornecedor_em", contract_evidence)
        self.relation(agency, contract, "orgao_contratante_de", contract_evidence)

        call_command("analisar_financiamento_pncp", limite_relacoes=100)

        alert = Alert.objects.get()
        self.assertIn("fornecimento de campanha", alert.summary)
        self.assertIn(company.name, alert.rationale)

    def test_personal_donor_is_not_automatically_matched_to_company_supplier(self):
        person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Doador Pessoa Física")
        candidate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Candidata")
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor")
        contract = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato")
        donation_evidence = self.evidence(self.tse, "TSE-PF-DONATION", 2026)
        contract_evidence = self.evidence(self.pncp, "PNCP-PF-TEST")
        self.relation(person, candidate, "doou_para", donation_evidence)
        self.relation(company, contract, "fornecedor_em", contract_evidence)
        call_command("analisar_financiamento_pncp", limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)

    def test_relationships_without_evidence_are_excluded(self):
        company, candidate, contract, agency = self.create_direct_overlap()
        donation = Relationship.objects.get(relationship_type="doou_para")
        donation.evidence.clear()
        call_command("analisar_financiamento_pncp", limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)
