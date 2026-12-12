import hashlib
import tempfile
import zipfile
from pathlib import Path

from django.test import TestCase, override_settings
from django.utils import timezone

from core.management.commands.importar_financas_tse import Command
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source


class TSECampaignFinanceImporterTests(TestCase):
    def setUp(self):
        self.command = Command()
        self.source = Source.objects.create(name="TSE — Prestação de Contas Eleitorais — receitas")
        self.run = IngestionRun.objects.create(source=self.source)

    def make_evidence(self, key):
        return Evidence.objects.create(
            source=self.source,
            external_id=key,
            collected_at=timezone.now(),
            sha256=hashlib.sha256(key.encode("utf-8")).hexdigest(),
            metadata={"record": {}},
        )

    def test_parse_receipt_keeps_public_cnpj_and_discards_cpf_and_sensitive_fields(self):
        row = {
            "SQ_CANDIDATO": "123456789012",
            "NM_CANDIDATO": "Candidata Exemplo",
            "SG_PARTIDO": "ABC",
            "SG_UF": "RJ",
            "DS_CARGO": "Deputado Estadual",
            "NR_CPF_CNPJ_DOADOR": "12.345.678/0001-90",
            "NM_DOADOR": "Empresa Doadora Ltda.",
            "VR_RECEITA": "1.234,56",
            "DT_RECEITA": "10/09/2026",
            "DS_RECEITA": "Doação de pessoa jurídica",
            "NR_CPF_CANDIDATO": "123.456.789-00",
            "DS_COR_RACA": "DADO SENSÍVEL",
        }
        parsed = self.command.parse_record(row, 2026, "receitas")
        self.assertEqual(parsed["cnpj_contraparte"], "12345678000190")
        self.assertEqual(parsed["valor"], "1234.56")
        self.assertEqual(parsed["data_lancamento"], "2026-09-10")
        self.assertNotIn("cpf", str(parsed).lower())
        self.assertNotIn("cor_raca", parsed)

    def test_parse_expense_uses_paid_or_contracted_amount_alias(self):
        row = {
            "SQ_CANDIDATO": "123456789012",
            "NM_CANDIDATO": "Candidato Exemplo",
            "NR_CPF_CNPJ_FORNECEDOR": "12345678000190",
            "NM_FORNECEDOR": "Fornecedor Campanha Ltda.",
            "VR_DESPESA_CONTRATADA": "2500,00",
            "DT_DESPESA": "2026-08-01",
            "DS_DESPESA": "Serviços gráficos",
        }
        parsed = self.command.parse_record(row, 2026, "despesas-contratadas")
        self.assertEqual(parsed["tipo_contraparte"], "PJ")
        self.assertEqual(parsed["valor"], "2500.00")
        self.assertEqual(parsed["descricao_lancamento"], "Serviços gráficos")

    def test_select_members_prefers_state_or_national_csv_without_duplicate_uf_files(self):
        class FakeArchive:
            def namelist(self):
                return [
                    "receitas_candidatos_2026_RJ.csv",
                    "receitas_candidatos_2026_SP.csv",
                    "receitas_candidatos_2026_BRASIL.csv",
                    "receitas_candidatos_doador_originario_2026_BRASIL.csv",
                ]
        archive = FakeArchive()
        self.assertEqual(
            self.command.select_members(archive, "receitas", 2026, "RJ", False),
            ["receitas_candidatos_2026_RJ.csv"],
        )
        self.assertEqual(
            self.command.select_members(archive, "receitas", 2026, "", True),
            ["receitas_candidatos_2026_BRASIL.csv"],
        )

    def test_company_donor_links_by_cnpj_to_candidate(self):
        candidate = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Candidata Exemplo")
        candidate_evidence = self.make_evidence("TSE-CANDIDATE-IDENTIFIER")
        candidate.source_evidence.add(candidate_evidence)
        EntityIdentifier.objects.create(
            entity=candidate,
            source_evidence=candidate_evidence,
            identifier_type=EntityIdentifier.Type.ELECTORAL,
            value="2026:123456789012",
            issuer="TSE",
        )
        parsed = self.command.parse_record({
            "SQ_CANDIDATO": "123456789012",
            "NM_CANDIDATO": "Candidata Exemplo",
            "NR_CPF_CNPJ_DOADOR": "12345678000190",
            "NM_DOADOR": "Empresa Doadora Ltda.",
            "VR_RECEITA": "1000,00",
            "DT_RECEITA": "10/09/2026",
        }, 2026, "receitas")
        evidence = self.make_evidence("TSE-RECEITA-1")
        self.command.create_campaign_relationship(evidence, parsed)

        donor = Entity.objects.get(
            entity_type=Entity.Type.COMPANY,
            identifiers__identifier_type=EntityIdentifier.Type.CNPJ,
            identifiers__value="12345678000190",
        )
        self.assertTrue(Relationship.objects.filter(
            source_entity=donor,
            target_entity=candidate,
            relationship_type="doou_para",
            evidence=evidence,
        ).exists())

    def test_pf_donor_is_not_matched_or_stored_by_cpf(self):
        parsed = self.command.parse_record({
            "SQ_CANDIDATO": "123456789012",
            "NM_CANDIDATO": "Candidata Exemplo",
            "NR_CPF_CNPJ_DOADOR": "***123456**",
            "NM_DOADOR": "Pessoa Doadora",
            "VR_RECEITA": "100,00",
        }, 2026, "receitas")
        evidence = self.make_evidence("TSE-RECEITA-PF")
        self.command.create_campaign_relationship(evidence, parsed)
        donor = Entity.objects.get(
            entity_type=Entity.Type.PERSON,
            name="Pessoa Doadora",
            source_evidence=evidence,
        )
        self.assertEqual(donor.name, "Pessoa Doadora")
        candidate = Entity.objects.get(identifiers__value="2026:123456789012")
        self.assertNotEqual(donor.pk, candidate.pk)
        self.assertNotIn("***123456**", str(evidence.metadata))

    def test_save_record_archives_minimized_campaign_evidence(self):
        parsed = self.command.parse_record({
            "SQ_CANDIDATO": "123456789012",
            "NM_CANDIDATO": "Candidata Exemplo",
            "NR_CPF_CNPJ_DOADOR": "***123456**",
            "NM_DOADOR": "Pessoa Doadora",
            "VR_RECEITA": "100,00",
        }, 2026, "receitas")
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                created = self.command.save_record(
                    source=self.source,
                    run=self.run,
                    parsed=parsed,
                    source_url="https://dadosabertos.tse.jus.br/dataset/prestacao-de-contas-eleitorais-2026",
                    download_url="https://cdn.tse.jus.br/example.zip",
                    source_file="receitas_candidatos_2026_RJ.csv",
                    row_number=2,
                )
                self.assertTrue(created)
                evidence = Evidence.objects.get(source=self.source)
                self.assertTrue(evidence.storage_key)
                self.assertNotIn("***123456**", str(evidence.metadata))
                self.assertNotIn("NR_CPF_CANDIDATO", str(evidence.metadata))
                self.assertNotIn("DS_COR_RACA", str(evidence.metadata))

    def test_invalid_candidate_or_missing_counterparty_is_rejected(self):
        self.assertIsNone(self.command.parse_record({"NM_CANDIDATO": "Sem ID"}, 2026, "receitas"))
        self.assertEqual(self.command.normalize_amount("1234.56"), "1234.56")
        self.assertEqual(self.command.normalize_amount("1.234,56"), "1234.56")
