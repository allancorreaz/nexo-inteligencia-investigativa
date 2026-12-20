from unittest import mock

from django.core.management.base import CommandError
from django.test import TestCase

from .management.commands import coletar_executivo_federal as executivo
from .management.commands.coletar_partidos_tse import Command as PartidosCommand
from .management.commands.coletar_stf import Command as StfCommand
from .models import Entity, Evidence, IngestionRun, PublicRole, Source

PAGE = "<html><body>" + "".join(
    f"<p><strong>Ministro de Estado da Pasta {i}</strong></p><p>Ministro Exemplo {i}</p>"
    for i in range(12)
) + "</body></html>"


class ExecutivoCollectorTests(TestCase):
    def test_parses_ministers_and_creates_roles(self):
        with mock.patch.object(executivo, "fetch_text", return_value=PAGE):
            executivo.Command().handle(timeout=10, sem_ministros=False)
        source = Source.objects.get(name=executivo.Command.source_name)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertEqual(IngestionRun.objects.get(source=source).records_seen, 14)
        self.assertTrue(PublicRole.objects.filter(role_name="Presidente da República").exists())
        self.assertEqual(PublicRole.objects.filter(role_name__startswith="Ministro de Estado").count(), 12)

    def test_layout_change_fails_without_writing(self):
        with mock.patch.object(executivo, "fetch_text", return_value="<html>vazio</html>"):
            with self.assertRaises(CommandError):
                executivo.Command().handle(timeout=10, sem_ministros=False)
        self.assertEqual(Evidence.objects.count(), 0)


class StfCollectorTests(TestCase):
    def test_collects_ministers_idempotently(self):
        StfCommand().handle()
        StfCommand().handle()
        source = Source.objects.get(name=StfCommand.source_name)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertEqual(Evidence.objects.filter(source=source).count(), 10)
        self.assertTrue(PublicRole.objects.filter(
            person__name="Edson Fachin", role_name__contains="Presidente").exists())


class PartidosCollectorTests(TestCase):
    def test_collects_parties_and_presidents(self):
        PartidosCommand().handle()
        source = Source.objects.get(name=PartidosCommand.source_name)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertEqual(Evidence.objects.filter(source=source).count(), 30)
        pt = Entity.objects.get(name="Partido dos Trabalhadores (PT)")
        self.assertTrue(PublicRole.objects.filter(
            organization=pt, role_name="Presidente nacional — PT").exists())
