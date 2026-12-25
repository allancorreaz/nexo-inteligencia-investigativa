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
