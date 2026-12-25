from django.test import SimpleTestCase

from core.management.commands.coletar_candidaturas_tse import Command


class NomeCandidatoTSETests(SimpleTestCase):
    def test_ignora_marcadores_do_tse(self):
        cmd = Command()
        record = {"NM_SOCIAL_CANDIDATO": "#NULO", "NM_CANDIDATO": "MARIA DA SILVA"}
        self.assertEqual(cmd._candidate_name(record, "123"), "MARIA DA SILVA")

    def test_usa_nome_social_quando_existe(self):
        cmd = Command()
        record = {"NM_SOCIAL_CANDIDATO": "ANA", "NM_CANDIDATO": "ANA PAULA"}
        self.assertEqual(cmd._candidate_name(record, "123"), "ANA")

    def test_cai_para_id_se_tudo_for_marcador(self):
        cmd = Command()
        record = {"NM_SOCIAL_CANDIDATO": "#NULO", "NM_CANDIDATO": "#NE"}
        self.assertEqual(cmd._candidate_name(record, "123"), "123")


class RecordFallbackTests(SimpleTestCase):
    def test_record_usa_summary_no_modo_metadata_only(self):
        from core.stats_views import _record

        self.assertEqual(_record({"summary": {"proposicao_id": "1"}}), {"proposicao_id": "1"})
        self.assertEqual(_record({"record": {"a": 1}, "summary": {"b": 2}}), {"a": 1})
        self.assertEqual(_record({}), {})
