import io
import tempfile
import zipfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from core.models import Evidence
from core.management.commands.coletar_cota_agregada import agregar
from core.stats_views import _spending_series

CAB = "txNomeParlamentar;cpf;ideCadastro;sgUF;sgPartido;numMes;vlrDocumento;vlrGlosa;vlrLiquido\n"


def zip_csv(linhas):
    pasta = Path(tempfile.mkdtemp())
    caminho = pasta / "Ano-2026.csv.zip"
    with zipfile.ZipFile(caminho, "w") as zf:
        zf.writestr("Ano-2026.csv", CAB + "\n".join(linhas) + "\n")
    return str(caminho)


class CotaAgregadaTests(TestCase):
    def test_agregar_soma_por_deputado_e_ignora_lideranca(self):
        linhas = [
            {"ideCadastro": "1", "vlrDocumento": "100.50", "vlrGlosa": "0.0", "vlrLiquido": "-100.50", "numMes": "1", "sgPartido": "pt", "sgUF": "rj", "txNomeParlamentar": "A"},
            {"ideCadastro": "1", "vlrDocumento": "50,00", "vlrGlosa": "0,50", "vlrLiquido": "-49,50", "numMes": "2", "sgPartido": "PT", "sgUF": "RJ", "txNomeParlamentar": "A"},
            {"ideCadastro": "", "vlrDocumento": "999", "numMes": "1"},
        ]
        totais, docs = agregar(linhas)
        self.assertEqual(list(totais), ["1"])
        self.assertEqual(str(totais["1"]["valor"]), "150.00")
        self.assertEqual(docs["1"], 2)
        self.assertEqual(totais["1"]["partido"], "PT")

    def test_arquivo_incompleto_nao_grava_nada(self):
        linhas = [f"Dep {i};111;{i};SP;PL;1;10.00;0.0;-10.00" for i in range(1, 6)] + ["Lider;1;;NA;PT;1;500.00;0.0;-500.00"]
        # Arquivo com poucos deputados (abaixo do mínimo padrão de 400) é recusado e nada é gravado.
        with self.assertRaises(Exception):
            call_command("coletar_cota_agregada", "--ano", "2026", "--arquivo", zip_csv(linhas))
        self.assertEqual(Evidence.objects.count(), 0)

    def test_comando_com_minimo_baixo(self):
        linhas = [f"Dep {i};111;{i};SP;PL;1;10.00;0.0;-10.00" for i in range(1, 6)]
        call_command("coletar_cota_agregada", "--ano", "2026", "--min-deputados", "1", "--arquivo", zip_csv(linhas))
        self.assertEqual(Evidence.objects.count(), 5)
        cobertura = _spending_series()["public_spending_coverage"]
        self.assertEqual(cobertura["deputies_with_data"], 5)
        self.assertEqual(cobertura["ufs"], ["SP"])
        total = _spending_series()["public_spending_by_party_year"]
        self.assertEqual(total[0]["party"], "PL")

    def test_totais_negativos_sao_recusados(self):
        linhas = [f"Dep {i};111;{i};SP;PL;1;-10.00;0.0;10.00" for i in range(1, 6)]
        with self.assertRaises(Exception):
            call_command("coletar_cota_agregada", "--ano", "2026", "--min-deputados", "1", "--arquivo", zip_csv(linhas))
        self.assertEqual(Evidence.objects.count(), 0)
