from django.test import TestCase
from django.utils import timezone

from core.management.commands.coletar_pncp import Command
from core.models import Entity, EntityIdentifier, Evidence, Relationship, Source


class PNCPContractRelationshipTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="PNCP — teste")
        self.evidence = Evidence.objects.create(
            source=self.source,
            external_id="PNCP-2026-001",
            source_url="https://pncp.gov.br/api/consulta/v1/contratos",
            collected_at=timezone.now(),
            sha256="a" * 64,
            metadata={"record": {}},
        )
        self.record = {
            "tipoPessoa": "PJ",
            "niFornecedor": "12.345.678/0001-90",
            "nomeRazaoSocialFornecedor": "Fornecedor Exemplo Ltda.",
            "numeroControlePNCP": "12345678000190-1-000001/2026",
            "orgaoEntidade": {
                "cnpj": "98.765.432/0001-10",
                "razaoSocial": "Município Exemplo",
            },
        }

    def test_contract_creates_entities_and_evidence_backed_relationships(self):
        Command().link_contract_entities(self.evidence, self.record)

        supplier = Entity.objects.get(entity_type=Entity.Type.COMPANY, name="Fornecedor Exemplo Ltda.")
        agency = Entity.objects.get(entity_type=Entity.Type.PUBLIC_BODY, name="Município Exemplo")
        contract = Entity.objects.get(entity_type=Entity.Type.CONTRACT)

        self.assertTrue(supplier.source_evidence.filter(pk=self.evidence.pk).exists())
        self.assertTrue(agency.source_evidence.filter(pk=self.evidence.pk).exists())
        self.assertTrue(contract.source_evidence.filter(pk=self.evidence.pk).exists())
        self.assertTrue(EntityIdentifier.objects.filter(
            entity=supplier, identifier_type=EntityIdentifier.Type.CNPJ, value="12345678000190",
        ).exists())
        self.assertEqual(Relationship.objects.count(), 2)
        self.assertEqual(
            Relationship.objects.filter(evidence=self.evidence).count(),
            2,
        )

    def test_reprocessing_same_contract_is_idempotent(self):
        command = Command()
        command.link_contract_entities(self.evidence, self.record)
        command.link_contract_entities(self.evidence, self.record)

        self.assertEqual(Entity.objects.count(), 3)
        self.assertEqual(EntityIdentifier.objects.count(), 3)
        self.assertEqual(Relationship.objects.count(), 2)

    def test_skips_personal_supplier_and_incomplete_contract(self):
        personal = {**self.record, "tipoPessoa": "PF"}
        incomplete = {**self.record, "numeroControlePNCP": ""}
        Command().link_contract_entities(self.evidence, personal)
        Command().link_contract_entities(self.evidence, incomplete)
        self.assertEqual(Entity.objects.count(), 0)
        self.assertEqual(Relationship.objects.count(), 0)

    def test_supports_alphanumeric_cnpj_format(self):
        self.assertEqual(Command.normalize_cnpj("12.abc.345/01de-35"), "12ABC34501DE35")
