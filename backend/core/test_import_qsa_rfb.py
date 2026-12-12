import hashlib
import tempfile

from django.test import TestCase, override_settings
from django.utils import timezone

from core.management.commands.importar_qsa_rfb import Command
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source


class ReceitaFederalQSAImporterTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="Receita Federal — Dados Abertos CNPJ (QSA)")
        self.run = IngestionRun.objects.create(source=self.source)
        self.command = Command()

    def make_evidence(self, key):
        return Evidence.objects.create(
            source=self.source,
            external_id=key,
            source_url="https://www.gov.br/receitafederal/dados",
            collected_at=timezone.now(),
            sha256=hashlib.sha256(key.encode("utf-8")).hexdigest(),
            metadata={"record": {}},
        )

    def test_pf_parser_discards_cpf_representative_and_age_fields(self):
        row = [
            "12345678", "2", "Pessoa Sócia", "***123456**", "22", "20200115",
            "", "***000000**", "Nome do Representante", "10", "5",
        ]
        parsed = self.command.parse_row(row)
        self.assertEqual(parsed["tipo_socio"], "PF")
        self.assertEqual(parsed["nome_socio"], "Pessoa Sócia")
        self.assertEqual(parsed["data_entrada_sociedade"], "2020-01-15")
        self.assertNotIn("cpf", str(parsed).lower())
        self.assertNotIn("representante", str(parsed).lower())
        self.assertNotIn("faixa_etaria", parsed)

    def test_pj_parser_preserves_only_public_cnpj_identifier(self):
        row = [
            "12345678", "1", "Empresa Sócia Ltda.", "11222333000181", "05",
            "20190501", "", "", "", "", "",
        ]
        parsed = self.command.parse_row(row)
        self.assertEqual(parsed["tipo_socio"], "PJ")
        self.assertEqual(parsed["cnpj_socio"], "11222333000181")
        self.assertNotIn("cpf", str(parsed).lower())

    def test_pf_relationship_is_evidence_backed_and_not_deduplicated_by_name(self):
        parsed = self.command.parse_row([
            "12345678", "2", "Pessoa Homônima", "***123456**", "22", "20200115",
            "", "***000000**", "Representante", "10", "5",
        ])
        first = self.make_evidence("QSA-PF-1")
        second = self.make_evidence("QSA-PF-2")

        self.command.create_shareholder_relationship(first, parsed, "2026-10")
        self.command.create_shareholder_relationship(second, parsed, "2026-10")

        people = Entity.objects.filter(entity_type=Entity.Type.PERSON, name="Pessoa Homônima")
        self.assertEqual(people.count(), 2)
        self.assertEqual(Relationship.objects.filter(relationship_type="socio_de").count(), 2)
        self.assertEqual(
            Relationship.objects.filter(relationship_type="socio_de", evidence=first).count(),
            1,
        )

    def test_pj_shareholder_links_root_company_and_existing_branch(self):
        branch = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa Filial")
        branch_evidence = self.make_evidence("PNCP-BRANCH")
        branch.source_evidence.add(branch_evidence)
        EntityIdentifier.objects.create(
            entity=branch,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value="12345678000190",
            issuer="PNCP",
            source_evidence=branch_evidence,
        )
        parsed = self.command.parse_row([
            "87654321", "1", "Empresa Sócia Ltda.", "12345678000190", "05",
            "20190501", "", "", "", "", "",
        ])
        evidence = self.make_evidence("QSA-PJ-1")

        self.command.create_shareholder_relationship(evidence, parsed, "2026-10")

        partner_root = Entity.objects.get(
            entity_type=Entity.Type.COMPANY,
            identifiers__issuer="Receita Federal — CNPJ Base",
            identifiers__value="12345678",
        )
        target_root = Entity.objects.get(
            entity_type=Entity.Type.COMPANY,
            identifiers__issuer="Receita Federal — CNPJ Base",
            identifiers__value="87654321",
        )
        self.assertTrue(Relationship.objects.filter(
            source_entity=partner_root,
            target_entity=target_root,
            relationship_type="socio_de",
            evidence=evidence,
        ).exists())
        self.assertTrue(Relationship.objects.filter(
            source_entity=branch,
            target_entity=partner_root,
            relationship_type="estabelecimento_de",
        ).exists())

    def test_save_record_archives_only_minimized_qsa_record(self):
        parsed = self.command.parse_row([
            "12345678", "2", "Pessoa Sócia", "***123456**", "22", "20200115",
            "", "***000000**", "Representante", "10", "5",
        ])
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                created = self.command.save_record(
                    source=self.source,
                    run=self.run,
                    parsed=parsed,
                    source_url="https://www.gov.br/receitafederal/dados",
                    source_file="Socios0.zip",
                    row_number=42,
                    competence="2026-10",
                )
                self.assertTrue(created)
                evidence = Evidence.objects.get(source=self.source)
                self.assertTrue(evidence.storage_key)
                self.assertNotIn("***123456**", str(evidence.metadata))
                self.assertNotIn("***000000**", str(evidence.metadata))
                self.assertNotIn("Nome do Representante", str(evidence.metadata))
                self.assertEqual(evidence.metadata["competencia"], "2026-10")

    def test_invalid_rows_and_cnpj_bases_are_rejected(self):
        self.assertIsNone(self.command.parse_row(["123", "2", "Pessoa"]))
        self.assertEqual(self.command.normalize_cnpj_base("12.345.678"), "12345678")
        self.assertEqual(self.command.normalize_cnpj_base("123"), "")
