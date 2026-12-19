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
        self.assertEqual(Command.extract_records({"contratos": records}), records)
        self.assertEqual(Command.extract_records([]), [])

    def test_rejects_unknown_response_shape(self):
        with self.assertRaises(CommandError):
            Command.extract_records({"unexpected": "shape"})

    def test_build_url_respects_supported_endpoint_parameters(self):
        url = Command.build_url(
            "contratos_municipio",
            {"params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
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


    def test_non_paginated_endpoint_does_not_receive_offset_parameters(self):
        config = {"params": ("tipo", "csv", "jsonfull")}
        url = Command.build_url(
            "penalidades_ressarcimento_municipio",
            config,
            {"tipo": "multa", "jsonfull": True},
            500,
            250,
        )
        params = parse_qs(urlparse(url).query)
        self.assertEqual(params["tipo"], ["multa"])
        self.assertEqual(params["csv"], ["false"])
        self.assertEqual(params["jsonfull"], ["true"])
        self.assertNotIn("inicio", params)
        self.assertNotIn("limite", params)
        self.assertFalse(Command.supports_pagination(config))

    def test_documented_endpoint_catalog_is_expanded(self):
        from core.management.commands.coletar_tcerj import ENDPOINTS
        self.assertIn("compras_diretas_municipio", ENDPOINTS)
        self.assertIn("receitas_estado", ENDPOINTS)
        self.assertIn("penalidades_ressarcimento_estado", ENDPOINTS)
        self.assertGreaterEqual(len(ENDPOINTS), 35)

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


    def test_empty_successful_response_activates_source(self):
        command = Command()
        command.fetch_json = lambda url, timeout: []
        command.handle(
            endpoint="contratos_estado",
            ano=None,
            municipio=None,
            tp_contrato=None,
            tipo=None,
            tipo_fornecedor=None,
            jsonfull=False,
            inicio=0,
            limite_pagina=100,
            max_paginas=1,
            timeout=5,
            pausa=0,
        )
        self.source.refresh_from_db()
        run = IngestionRun.objects.filter(source=self.source).latest("created_at")
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
        self.assertEqual(run.records_seen, 0)
        # Padrão único (core.source_activation): sucesso ativa a fonte,
        # inclusive sucesso vazio.
        self.assertEqual(self.source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(self.source.last_success_at)

    def test_positive_response_activates_source(self):
        command = Command()
        command.fetch_json = lambda url, timeout: [{"id": "CTR-TEST-1"}]
        command.save_evidence = lambda **kwargs: True
        command.handle(
            endpoint="contratos_estado",
            ano=None,
            municipio=None,
            tp_contrato=None,
            tipo=None,
            tipo_fornecedor=None,
            jsonfull=False,
            inicio=0,
            limite_pagina=100,
            max_paginas=1,
            timeout=5,
            pausa=0,
        )
        self.source.refresh_from_db()
        run = IngestionRun.objects.filter(source=self.source).latest("created_at")
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
        self.assertEqual(run.records_seen, 1)
        self.assertEqual(self.source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(self.source.last_success_at)

    def test_external_identifier_uses_known_public_keys(self):
        self.assertEqual(Command.external_identifier({"numeroContrato": "2025/001"}), "2025/001")
        self.assertEqual(Command.external_identifier({"unknown": "x"}), "")
