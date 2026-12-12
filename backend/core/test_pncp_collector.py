from unittest.mock import patch

from django.test import TestCase

from core.management.commands.coletar_pncp import Command, SOURCE_NAME
from core.models import IngestionRun, Source


class PNCPCollectorStatusTests(TestCase):
    @patch("core.management.commands.coletar_pncp.time.sleep")
    @patch.object(Command, "consultar_pagina", return_value=[])
    def test_successful_collection_activates_source_and_records_last_success(
        self, _consultar_pagina, _sleep,
    ):
        source = Source.objects.create(
            name=SOURCE_NAME,
            status=Source.Status.PREPARATION,
        )

        Command().handle(
            data_inicial="20260101",
            data_final="20260102",
            pagina_inicial=1,
            max_paginas=1,
            tamanho_pagina=10,
        )

        source.refresh_from_db()
        run = IngestionRun.objects.get(source=source)
        self.assertEqual(source.status, Source.Status.ACTIVE)
        self.assertIsNotNone(source.last_success_at)
        self.assertEqual(run.status, IngestionRun.Status.SUCCEEDED)
