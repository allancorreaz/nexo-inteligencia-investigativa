import json
from io import StringIO

from django.core.management import call_command, CommandError
from django.test import TestCase
from django.utils import timezone

from core.models import Entity, Evidence, IngestionRun, Relationship, Source


class OperationalHealthReportTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            name="Fonte de teste",
            status=Source.Status.ACTIVE,
        )
        self.run = IngestionRun.objects.create(
            source=self.source,
            status=IngestionRun.Status.FAILED,
            started_at=timezone.now(),
            finished_at=timezone.now(),
            error_summary="Falha simulada",
        )
        self.evidence = Evidence.objects.create(
            source=self.source,
            collected_at=timezone.now(),
            sha256="a" * 64,
            metadata={"record": {"id": "evidence-1"}},
        )
        self.person = Entity.objects.create(entity_type=Entity.Type.PERSON, name="Pessoa")
        self.company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name="Empresa")
        Relationship.objects.create(
            source_entity=self.person,
            target_entity=self.company,
            relationship_type="socio_de",
            status=Relationship.Status.OBSERVED,
        )

    def test_json_report_exposes_operational_and_evidence_gaps(self):
        output = StringIO()
        call_command("verificar_saude_operacional", "--json", stdout=output)
        report = json.loads(output.getvalue())
        self.assertEqual(report["sources"]["active_never_collected"], 1)
        self.assertEqual(report["ingestion"]["failed_24h"], 1)
        self.assertEqual(report["evidence"]["missing_archive_key"], 1)
        self.assertEqual(report["relationships"]["without_evidence"], 1)
        self.assertEqual(report["latest_ingestion_runs"][0]["error_summary"], "Falha simulada")

    def test_strict_mode_fails_when_critical_gaps_exist(self):
        with self.assertRaises(CommandError):
            call_command("verificar_saude_operacional", "--strict", stdout=StringIO())
