import os
from unittest import mock

from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .management.commands.coletar_cartao_corporativo import Command
from .models import Entity, Evidence, IngestionRun, Relationship, Source

SAMPLE = {
    "id": 123456,
    "mesExtrato": "11/2026",
    "dataTransacao": "05/11/2026",
    "valorTransacao": 349.9,
    "tipoCartao": {"descricao": "CPGF"},
    "portador": {"nome": "MARIA EXEMPLO", "cpfFormatado": "***.123.456-**"},
    "unidadeGestora": {
        "codigo": "170001",
        "nome": "Unidade Exemplo",
        "orgaoVinculado": {"codigoSIAFI": "17000", "nome": "Ministério Exemplo", "sigla": "ME"},
        "orgaoMaximo": {"codigoSIAFI": "17000", "nome": "Ministério Exemplo", "sigla": "ME"},
    },
    "estabelecimento": {"nome": "LOJA EXEMPLO LTDA", "cnpjFormatado": "12.345.678/0001-90"},
}


@override_settings(PORTAL_TRANSPARENCIA_API_KEY="")
class CartaoCorporativoCollectorTests(TestCase):
    def options(self, **overrides):
        base = {
            "mes_inicio": "11/2026",
            "mes_fim": "11/2026",
            "codigo_orgao": None,
            "max_paginas": 1,
            "limite_registros": 0,
            "pausa": 0,
            "timeout": 10,
        }
        base.update(overrides)
        return base

    def test_missing_key_fails_clearly(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(CommandError):
                Command().handle(**self.options())

    def test_invalid_month_fails(self):
        with mock.patch.dict(os.environ, {"NEXO_CGU_API_KEY": "test-key"}):
            with self.assertRaises(CommandError):
                Command().handle(**self.options(mes_inicio="2026-11"))

    def test_collects_evidence_entities_and_relationship(self):
        command = Command()
        command.get_json = lambda params, *a, **k: [SAMPLE]
        with mock.patch.dict(os.environ, {"NEXO_CGU_API_KEY": "test-key"}):
            command.handle(**self.options())

        source = Source.objects.get(name="Portal da Transparência — Cartão corporativo (CPGF)")
        run = IngestionRun.objects.get(source=source)
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
        self.assertEqual(run.records_seen, 1)
        self.assertEqual(run.records_created, 1)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)

        evidence = Evidence.objects.get(source=source)
        self.assertEqual(len(evidence.sha256), 64)
        self.assertNotIn("record", evidence.metadata)  # payload bruto fora do banco
        self.assertEqual(evidence.metadata["_archive"]["backend"], "source-reproducible")

        holder = Entity.objects.get(entity_type=Entity.Type.PERSON, name="MARIA EXEMPLO")
        body = Entity.objects.get(entity_type=Entity.Type.PUBLIC_BODY, name="Ministério Exemplo")
        relationship = Relationship.objects.get(
            source_entity=holder, target_entity=body,
            relationship_type="portador_cartao_corporativo",
        )
        self.assertIn(evidence, relationship.evidence.all())

    def test_idempotent_second_run(self):
        for _ in range(2):
            command = Command()
            command.get_json = lambda params, *a, **k: [SAMPLE]
            with mock.patch.dict(os.environ, {"NEXO_CGU_API_KEY": "test-key"}):
                command.handle(**self.options())
        self.assertEqual(Evidence.objects.count(), 1)
        self.assertEqual(Entity.objects.filter(entity_type=Entity.Type.PERSON).count(), 1)

    def test_empty_successful_result_activates_source(self):
        command = Command()
        command.get_json = lambda params, *a, **k: []
        with mock.patch.dict(os.environ, {"NEXO_CGU_API_KEY": "test-key"}):
            command.handle(**self.options())
        source = Source.objects.get(name="Portal da Transparência — Cartão corporativo (CPGF)")
        # Regra do projeto: consulta vazia porém bem-sucedida ativa a fonte (igual aos demais coletores).
        self.assertEqual(source.status, Source.Status.ACTIVE)
