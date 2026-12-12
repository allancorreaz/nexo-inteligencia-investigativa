from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from core.models import Alert, Entity, Evidence, Relationship, Source


class CorporateNetworkAnalysisTests(TestCase):
    def setUp(self):
        self.pncp = Source.objects.create(name="PNCP — teste de rede")
        self.qsa = Source.objects.create(name="RFB QSA — teste de rede")
        self.now = timezone.now()

    def evidence(self, source, key):
        return Evidence.objects.create(
            source=source,
            external_id=key,
            collected_at=self.now,
            sha256=(key.encode("utf-8").hex() + "0" * 64)[:64],
            metadata={"record": {"id": key}},
        )

    def relationship(self, source, target, relation_type, evidence, status=Relationship.Status.OBSERVED):
        relation = Relationship.objects.create(
            source_entity=source,
            target_entity=target,
            relationship_type=relation_type,
            status=status,
            description="Relação de teste sustentada por evidência.",
        )
        if evidence:
            relation.evidence.add(evidence)
        return relation

    def create_two_supplier_network(self):
        parent = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Holding Exemplo")
        root_a = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Raiz A")
        root_b = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Raiz B")
        branch_a = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor A")
        branch_b = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor B")
        contract_a = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato A")
        contract_b = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato B")
        agency_a = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão A")
        agency_b = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Órgão B")

        qsa_a = self.evidence(self.qsa, "QSA-A")
        qsa_b = self.evidence(self.qsa, "QSA-B")
        pncp_a = self.evidence(self.pncp, "PNCP-A")
        pncp_b = self.evidence(self.pncp, "PNCP-B")

        self.relationship(parent, root_a, "socio_de", qsa_a)
        self.relationship(parent, root_b, "socio_de", qsa_b)
        self.relationship(branch_a, root_a, "estabelecimento_de", qsa_a)
        self.relationship(branch_b, root_b, "estabelecimento_de", qsa_b)
        self.relationship(branch_a, contract_a, "fornecedor_em", pncp_a)
        self.relationship(branch_b, contract_b, "fornecedor_em", pncp_b)
        self.relationship(agency_a, contract_a, "orgao_contratante_de", pncp_a)
        self.relationship(agency_b, contract_b, "orgao_contratante_de", pncp_b)
        return {
            "companies": [parent, root_a, root_b, branch_a, branch_b],
            "contracts": [contract_a, contract_b],
            "agencies": [agency_a, agency_b],
        }

    def test_creates_informational_alert_for_related_supplier_companies(self):
        network = self.create_two_supplier_network()
        call_command("analisar_rede_societaria", minimo_fornecedores=2, limite_relacoes=100)

        self.assertEqual(Alert.objects.count(), 1)
        alert = Alert.objects.get()
        self.assertEqual(alert.severity, "info")
        self.assertEqual(alert.entities.count(), 9)
        self.assertEqual(alert.relationships.count(), 8)
        self.assertEqual(alert.evidence.count(), 4)
        self.assertEqual(alert.entities.filter(entity_type=Entity.Type.COMPANY).count(), 5)

    def test_analysis_is_idempotent_for_same_relationship_network(self):
        self.create_two_supplier_network()
        call_command("analisar_rede_societaria", minimo_fornecedores=2, limite_relacoes=100)
        call_command("analisar_rede_societaria", minimo_fornecedores=2, limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 1)

    def test_rejected_or_unsupported_edges_do_not_create_network_alert(self):
        parent = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Holding")
        supplier_a = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor A")
        supplier_b = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Fornecedor B")
        contract_a = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato A")
        contract_b = Entity.objects.create(entity_type=Entity.Type.CONTRACT, name="Contrato B")
        evidence = self.evidence(self.qsa, "QSA-REJECTED")
        self.relationship(parent, supplier_a, "socio_de", evidence, status=Relationship.Status.REJECTED)
        self.relationship(parent, supplier_b, "socio_de", evidence, status=Relationship.Status.REJECTED)
        self.relationship(supplier_a, contract_a, "fornecedor_em", None)
        self.relationship(supplier_b, contract_b, "fornecedor_em", None)
        call_command("analisar_rede_societaria", minimo_fornecedores=2, limite_relacoes=100)
        self.assertEqual(Alert.objects.count(), 0)
