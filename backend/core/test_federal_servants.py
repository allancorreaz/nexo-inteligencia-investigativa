from django.test import TestCase, override_settings

from .management.commands.coletar_servidores_federais import Command
from .models import IngestionRun, Source


@override_settings(PORTAL_TRANSPARENCIA_API_KEY="test-api-key")
class FederalServantsSourceStatusTests(TestCase):
    def options(self):
        return {
            "orgao": "37000",
            "todos_orgaos": False,
            "limite_orgaos": 10,
            "max_paginas": 1,
            "limite_registros": 1,
            "vinculo": "ambos",
            "pausa": 0,
            "timeout": 10,
        }

    def test_empty_successful_query_activates_source(self):
        command = Command()
        command.fetch_organizations = lambda *args, **kwargs: [{"codigo": "37000"}]
        command.get_json = lambda *args, **kwargs: []

        command.handle(**self.options())

        source = Source.objects.get(
            name="Portal da Transparência — Servidores do Poder Executivo Federal"
        )
        run = IngestionRun.objects.get(source=source)
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
        self.assertEqual(run.records_seen, 0)
        # Padrão único (core.source_activation): sucesso ativa a fonte,
        # inclusive sucesso vazio.
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)

    def test_positive_sample_activates_source(self):
        command = Command()
        command.fetch_organizations = lambda *args, **kwargs: [{"codigo": "37000"}]
        command.get_json = lambda *args, **kwargs: [{"servidor": {"id": "sample"}}]
        command.save_server = lambda *args, **kwargs: True

        command.handle(**self.options())

        source = Source.objects.get(
            name="Portal da Transparência — Servidores do Poder Executivo Federal"
        )
        run = IngestionRun.objects.get(source=source)
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
        self.assertEqual(run.records_seen, 1)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)
