import hashlib
import tempfile
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from core.management.commands.coletar_camara_deputados import Command
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, PublicRole, Relationship, Source


class ChamberOfDeputiesCollectorTests(TestCase):
    def setUp(self):
        self.command = Command()
        self.source = Source.objects.create(name="Câmara — teste")
        self.run = IngestionRun.objects.create(source=self.source)
        self.now = timezone.now()

    def evidence(self, key):
        return Evidence.objects.create(
            source=self.source,
            external_id=key,
            collected_at=self.now,
            sha256=hashlib.sha256(key.encode("utf-8")).hexdigest(),
            metadata={"record": {"id": key}},
        )

    def test_fetch_pages_uses_only_common_documented_pagination_parameters(self):
        first_page = [{"id": index} for index in range(100)]
        second_page = [{"id": 101}]
        with patch.object(
            self.command,
            "fetch_json",
            side_effect=[{"dados": first_page}, {"dados": second_page}],
        ) as fetch:
            with patch("core.management.commands.coletar_camara_deputados.time.sleep"):
                result = self.command.fetch_pages("/deputados", {"idLegislatura": 57}, 5, 0)
        self.assertEqual(len(result), 101)
        self.assertEqual(fetch.call_args_list[0].args[1], {
            "pagina": 1, "itens": 100, "idLegislatura": 57,
        })
        self.assertEqual(fetch.call_args_list[1].args[1]["pagina"], 2)

    def test_expense_parser_preserves_cnpj_but_not_cpf(self):
        parsed = self.command.parse_expense({
            "nomeFornecedor": "Fornecedor Exemplo",
            "cnpjCpfFornecedor": "12.345.678/0001-90",
            "valorDocumento": "1.234,56",
            "dataDocumento": "2026-06-01T00:00:00",
            "tipoDespesa": "Divulgação da atividade parlamentar",
            "codDocumento": 12345,
            "urlDocumento": "https://www.camara.leg.br/documento.pdf",
            "cpf": "12345678900",
        }, {
            "deputado_id": "1001",
            "nome": "Deputado Exemplo",
            "partido": "ABC",
            "uf": "RJ",
        }, 2026)
        self.assertEqual(parsed["fornecedor_cnpj"], "12345678000190")
        self.assertEqual(parsed["valor"], "1234.56")
        self.assertEqual(parsed["data_documento"], "2026-06-01")
        self.assertNotIn("cpf", str(parsed).lower())

    def test_expense_link_connects_deputy_to_company_supplier_by_cnpj(self):
        deputy = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Deputado Exemplo")
        parsed = {
            "deputado_id": "1001",
            "fornecedor_nome": "Fornecedor Exemplo",
            "fornecedor_tipo": "PJ",
            "fornecedor_cnpj": "12345678000190",
            "tipo_despesa": "Divulgação",
            "valor": "1234.56",
            "data_documento": "2026-06-01",
            "documento_numero": "NF-123",
            "documento_id": "123",
        }
        evidence = self.evidence("EXPENSE-CNPJ")
        self.command.link_expense(deputy, parsed, evidence)
        supplier = Entity.objects.get(
            entity_type=Entity.Type.COMPANY,
            identifiers__value="12345678000190",
        )
        self.assertTrue(Relationship.objects.filter(
            source_entity=deputy,
            target_entity=supplier,
            relationship_type="despesa_parlamentar_com",
            evidence=evidence,
        ).exists())

    def test_mandate_role_is_documented_without_inventing_individual_dates(self):
        person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Deputado Exemplo")
        chamber = Entity.objects.create(entity_type=Entity.Type.PUBLIC_BODY, name="Câmara dos Deputados")
        evidence = self.evidence("DEPUTY-1001")
        record = {
            "partido": "ABC",
            "uf": "RJ",
            "legislatura": 57,
            "legislatura_inicio": "2023-02-01",
            "legislatura_fim": "2027-01-31",
            "periodo_individual": "Não inferido.",
        }
        self.command.create_mandate(person, chamber, record, evidence)
        role = PublicRole.objects.get(person=person)
        self.assertEqual(role.category, PublicRole.Category.ELECTED_MANDATE)
        self.assertIsNone(role.valid_from)
        self.assertIsNone(role.valid_to)
        self.assertTrue(Relationship.objects.filter(
            source_entity=person,
            target_entity=chamber,
            relationship_type="mandato_documentado_em",
            evidence=evidence,
        ).exists())

    def test_deputy_resolution_uses_official_chamber_id(self):
        evidence = self.evidence("DEPUTY-1001")
        person = self.command.resolve_deputy({
            "deputado_id": "1001",
            "nome": "Deputado Exemplo",
        }, evidence)
        identifier = EntityIdentifier.objects.get(entity=person)
        self.assertEqual(identifier.issuer, "Câmara dos Deputados")
        self.assertEqual(identifier.value, "1001")
        self.assertEqual(person.entity_type, Entity.Type.PERSON)

    def test_proposition_parser_keeps_public_legislative_fields(self):
        parsed = self.command.parse_proposition({
            "id": 123,
            "siglaTipo": "PL",
            "numero": 456,
            "ano": 2026,
            "ementa": "Dispõe sobre matéria de interesse público.",
            "dataApresentacao": "2026-02-01T00:00:00",
            "uri": "https://dadosabertos.camara.leg.br/api/v2/proposicoes/123",
            "urlInteiroTeor": "https://www.camara.leg.br/proposicoes/123",
        }, {"deputado_id": "1001", "nome": "Deputado Exemplo"})
        self.assertEqual(parsed["proposicao_id"], "123")
        self.assertEqual(parsed["tipo"], "PL")
        self.assertEqual(parsed["data_apresentacao"], "2026-02-01")


    def test_full_collection_creates_mandate_expense_and_proposition_evidence(self):
        deputy = {
            "id": 1001,
            "nome": "Deputado Exemplo",
            "siglaPartido": "ABC",
            "siglaUf": "RJ",
            "uri": "https://dadosabertos.camara.leg.br/api/v2/deputados/1001",
        }
        expense = {
            "nomeFornecedor": "Fornecedor Exemplo",
            "cnpjCpfFornecedor": "12345678000190",
            "valorDocumento": "1000.00",
            "dataDocumento": "2026-06-01T00:00:00",
            "tipoDespesa": "Divulgação",
            "codDocumento": 123,
            "numDocumento": "NF-123",
            "urlDocumento": "https://www.camara.leg.br/documento.pdf",
        }
        proposition = {
            "id": 555,
            "siglaTipo": "PL",
            "numero": 10,
            "ano": 2026,
            "ementa": "Proposição de teste.",
            "dataApresentacao": "2026-02-01T00:00:00",
            "uri": "https://dadosabertos.camara.leg.br/api/v2/proposicoes/555",
            "urlInteiroTeor": "https://www.camara.leg.br/proposicoes/555",
        }

        def pages(path, filters, max_pages, delay):
            if path == "/deputados":
                return [deputy]
            if path.endswith("/despesas"):
                return [expense]
            if path == "/proposicoes":
                return [proposition]
            return []

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                with patch.object(
                    Command,
                    "fetch_json",
                    return_value={"dados": {"id": 57, "dataInicio": "2023-02-01", "dataFim": "2027-01-31"}},
                ):
                    with patch.object(Command, "fetch_pages", side_effect=pages):
                        with patch("core.management.commands.coletar_camara_deputados.time.sleep"):
                            from django.core.management import call_command
                            call_command(
                                "coletar_camara_deputados",
                                ano=2026,
                                legislatura=57,
                                max_deputados=1,
                                max_paginas_deputados=1,
                                max_paginas_despesas=1,
                                include_proposicoes=True,
                                max_paginas_proposicoes=1,
                                delay=0,
                            )

        person = Entity.objects.get(name="Deputado Exemplo")
        supplier = Entity.objects.get(name="Fornecedor Exemplo")
        proposition_entity = Entity.objects.get(name="PL 10/2026")
        self.assertTrue(PublicRole.objects.filter(person=person, category=PublicRole.Category.ELECTED_MANDATE).exists())
        self.assertTrue(Relationship.objects.filter(source_entity=person, target_entity=supplier, relationship_type="despesa_parlamentar_com").exists())
        self.assertTrue(Relationship.objects.filter(source_entity=person, target_entity=proposition_entity, relationship_type="apresentou_proposicao").exists())
        self.assertEqual(IngestionRun.objects.filter(status=IngestionRun.Status.SUCCEEDED).count(), 3)

    def test_save_evidence_archives_only_selected_fields(self):
        record = {
            "deputado_id": "1001",
            "fornecedor_nome": "Fornecedor Exemplo",
            "fornecedor_cnpj": "12345678000190",
            "valor": "1234.56",
        }
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                evidence, created = self.command.save_evidence(
                    source=self.source,
                    run=self.run,
                    record=record,
                    source_url="https://dadosabertos.camara.leg.br/api/v2/deputados/1001/despesas",
                    external_id="CD-EXP-1001-123",
                    connector="Câmara — teste",
                )
                self.assertTrue(created)
                self.assertTrue(evidence.storage_key)
                self.assertNotIn("cpf", str(evidence.metadata["record"]).lower())
