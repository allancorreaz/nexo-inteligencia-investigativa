import json
import tempfile
from urllib.parse import parse_qs, urlparse

from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from core.management.commands.coletar_tcerj import Command
from core.models import Evidence, IngestionRun, Source


class TCERJCollectorTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(name="TCE-RJ — API de Dados Abertos")
        self.run = IngestionRun.objects.create(source=self.source)

    def test_extracts_list_and_common_paginated_envelopes(self):
        records = [{"id": 1}, {"id": 2}]
        self.assertEqual(Command.extract_records(records), records)
        self.assertEqual(Command.extract_records({"data": records, "total": 2}), records)
        self.assertEqual(Command.extract_records({"result": {"items": records}}), records)
        self.assertEqual(Command.extract_records([]), [])

    def test_rejects_unknown_response_shape(self):
        with self.assertRaises(CommandError):
            Command.extract_records({"unexpected": "shape"})

    def test_build_url_respects_supported_endpoint_parameters(self):
        url = Command.build_url(
            "contratos_municipio",
            {"params": ("ano", "municipio", "inicio", "limite")},
            {"ano": 2025, "municipio": "Itaguaí"},
            100,
            250,
        )
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc, "dados.tcerj.tc.br")
        self.assertEqual(params["ano"], ["2025"])
        self.assertEqual(params["municipio"], ["Itaguaí"])
        self.assertEqual(params["inicio"], ["100"])
        self.assertEqual(params["limite"], ["250"])

    def test_save_evidence_archives_query_context_and_license(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                created = Command().save_evidence(
                    source=self.source,
                    run=self.run,
                    endpoint="contratos_municipio",
                    record={"id": "CTR-2025-1", "objeto": "Serviço público"},
                    url="https://dados.tcerj.tc.br/api/v1/contratos_municipio?ano=2025",
                    offset=0,
                    row_index=0,
                    options={"ano": 2025, "municipio": "Itaguaí"},
                )
                self.assertTrue(created)
                evidence = Evidence.objects.get(source=self.source)
                self.assertTrue(evidence.storage_key)
                self.assertEqual(evidence.metadata["license"], "Open Database License (ODbL)")
                self.assertEqual(evidence.metadata["query_context"]["municipio"], "Itaguaí")
                self.assertTrue(evidence.sha256)

    def test_external_identifier_uses_known_public_keys(self):
        self.assertEqual(Command.external_identifier({"numeroContrato": "2025/001"}), "2025/001")
        self.assertEqual(Command.external_identifier({"unknown": "x"}), "")
