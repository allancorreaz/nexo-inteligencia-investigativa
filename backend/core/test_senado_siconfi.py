from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from core.management.commands.coletar_senado import Command as SenadoCommand
from core.management.commands.coletar_siconfi import Command as SiconfiCommand
from core.models import Entity, Evidence, PublicRole, Source
from core.source_activation import mark_source_success

SENADO_PAYLOAD = {
    "ListaParlamentarEmExercicio": {
        "Parlamentares": {"Parlamentar": [
            {
                "IdentificacaoParlamentar": {
                    "CodigoParlamentar": "1234",
                    "NomeParlamentar": "Fulana Exemplo",
                    "NomeCompletoParlamentar": "Fulana de Tal Exemplo",
                    "SiglaPartidoParlamentar": "XYZ",
                    "UfParlamentar": "RJ",
                },
                "Mandato": {"CodigoMandato": "99"},
            },
            {
                "IdentificacaoParlamentar": {
                    "CodigoParlamentar": "5678",
                    "NomeCompletoParlamentar": "Beltrano Exemplo",
                    "SiglaPartidoParlamentar": "ABC",
                    "UfParlamentar": "SP",
                },
                "Mandato": {},
            },
        ]}
    }
}

SICONFI_PAYLOAD = {
    "items": [
        {"cod_ibge": 3304557, "ente": "Rio de Janeiro", "uf": "RJ", "esfera": "M"},
        {"cod_ibge": 3550308, "ente": "São Paulo", "uf": "SP", "esfera": "M"},
    ],
    "hasMore": False,
}


class SenadoCollectorTests(TestCase):
    def test_collects_senators_and_activates_source(self):
        with patch.object(SenadoCommand, "fetch_json", return_value=SENADO_PAYLOAD):
            call_command("coletar_senado")
        source = Source.objects.get(name="Senado Federal — Senadores em exercício")
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)
        self.assertEqual(Evidence.objects.filter(source=source).count(), 2)
        self.assertEqual(PublicRole.objects.filter(role_name__startswith="Senador").count(), 2)
        self.assertTrue(Entity.objects.filter(name="Fulana de Tal Exemplo").exists())

    def test_uf_filter_and_idempotence(self):
        with patch.object(SenadoCommand, "fetch_json", return_value=SENADO_PAYLOAD):
            call_command("coletar_senado", uf="RJ")
            call_command("coletar_senado", uf="RJ")
        self.assertEqual(Evidence.objects.count(), 1)
        self.assertEqual(PublicRole.objects.count(), 1)


class SiconfiCollectorTests(TestCase):
    def test_collects_entities_and_activates_source(self):
        with patch.object(SiconfiCommand, "fetch_json", return_value=SICONFI_PAYLOAD):
            call_command("coletar_siconfi", uf="RJ")
        source = Source.objects.get(name="Tesouro Nacional — SICONFI (entes declarantes)")
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)
        self.assertEqual(Evidence.objects.filter(source=source).count(), 1)
        self.assertTrue(Entity.objects.filter(name="Rio de Janeiro").exists())


class SourceActivationTests(TestCase):
    def test_empty_success_also_activates(self):
        source = Source.objects.create(
            name="Fonte teste", publisher="X", base_url="https://example.org",
            status=Source.Status.PREPARATION,
        )
        self.assertTrue(mark_source_success(source, 0))
        source.refresh_from_db()
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)
