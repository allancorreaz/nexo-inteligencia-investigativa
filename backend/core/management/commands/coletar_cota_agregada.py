"""Totais da Cota Parlamentar por deputado, a partir do arquivo oficial da Câmara.

Baixa o CSV anual (https://www.camara.leg.br/cotas/Ano-AAAA.csv.zip), soma os valores
líquidos por deputado e guarda UMA evidência por deputado (cerca de 513), em vez de uma
por despesa. Assim o painel cobre todos os deputados sem estourar o tamanho do snapshot.
Não guarda CPF nem fornecedor: só nome público do parlamentar, partido, UF e totais.
"""
import csv
import hashlib
import io
import zipfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import CommandError
from django.utils import timezone

from core.models import Evidence, IngestionRun

from .coletar_camara_bulk import CEAP_SOURCE, Command as BulkCommand


def _valor(texto):
    texto = (texto or "").strip()
    if not texto:
        return Decimal("0")
    if "," in texto and "." in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        return Decimal(texto)
    except InvalidOperation:
        return Decimal("0")


def agregar(linhas):
    """Soma vlrLiquido por deputado. Ignora lideranças e linhas sem identificador."""
    totais = {}
    docs = defaultdict(int)
    for linha in linhas:
        deputado = (linha.get("ideCadastro") or "").strip()
        if not deputado:
            continue
        mes = int((linha.get("numMes") or "0") or 0)
        item = totais.setdefault(deputado, {
            "valor": Decimal("0"), "nome": "", "partido": "", "uf": "", "_mes": -1,
        })
        # Líquido = valor do documento menos a glosa. A coluna vlrLiquido do arquivo de 2026
        # vem com o sinal trocado na maioria das linhas, por isso não é usada.
        item["valor"] += _valor(linha.get("vlrDocumento")) - _valor(linha.get("vlrGlosa"))
        docs[deputado] += 1
        if mes >= item["_mes"]:
            item.update(_mes=mes, nome=(linha.get("txNomeParlamentar") or "").strip(),
                        partido=(linha.get("sgPartido") or "").strip().upper(),
                        uf=(linha.get("sgUF") or "").strip().upper())
    return totais, docs


class Command(BulkCommand):
    help = "Importa os totais anuais da Cota Parlamentar por deputado (arquivo oficial agregado)."

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int, default=2026)
        parser.add_argument("--min-deputados", type=int, default=400)
        parser.add_argument("--arquivo", help="ZIP local (testes). Sem isso, baixa do site da Câmara.")

    def handle(self, *args, **options):
        ano = options["ano"]
        minimo = options["min_deputados"]
        url = f"https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip"
        caminho = Path(options["arquivo"]) if options.get("arquivo") else self.download_to_temp(url)
        try:
            digest_arquivo = hashlib.sha256(caminho.read_bytes()).hexdigest()
            with zipfile.ZipFile(caminho) as zf:
                nomes = [n for n in zf.namelist() if n.lower().endswith(".csv")]
                if len(nomes) != 1:
                    raise CommandError(f"Esperado um CSV no ZIP; encontrados {len(nomes)}.")
                with zf.open(nomes[0]) as bruto:
                    texto = io.TextIOWrapper(bruto, encoding="utf-8-sig", newline="")
                    totais, docs = agregar(csv.DictReader(texto, delimiter=";"))
        finally:
            if not options.get("arquivo"):
                caminho.unlink(missing_ok=True)
        if len(totais) < minimo:
            raise CommandError(f"Só {len(totais)} deputados no arquivo (mínimo {minimo}). Nada foi gravado.")

        # Validação do próprio sistema: totais absurdos nunca são gravados.
        total_geral = sum(t["valor"] for t in totais.values())
        negativos = sum(1 for t in totais.values() if t["valor"] < 0)
        if total_geral <= 0 or total_geral > Decimal("2000000000") or negativos > max(2, len(totais) // 50):
            raise CommandError(
                f"Totais inconsistentes (soma R$ {total_geral:,.2f}; {negativos} deputados negativos). Nada foi gravado."
            )

        registros = []
        for deputado, t in sorted(totais.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
            registros.append({
                "agregado": True, "ano": str(ano), "deputado_id": deputado,
                "nome": t["nome"], "partido": t["partido"], "uf": t["uf"],
                "valor": str(t["valor"].quantize(Decimal("0.01"))),
                "documentos": docs[deputado],
                "arquivo_oficial": url, "arquivo_sha256": digest_arquivo,
            })

        source = self.get_source(
            CEAP_SOURCE, "Despesas da Cota para o Exercício da Atividade Parlamentar.",
            "https://www.camara.leg.br/cotas", "Arquivo CSV oficial agregado por deputado",
        )
        run = self.start_run(source)
        try:
            # Substitui os totais do mesmo ano (cada coleta traz o acumulado atualizado).
            Evidence.objects.filter(source=source, external_id__startswith=f"CD-CEAP-TOTAL-{ano}-").delete()
            self.persist_records(source, run, registros, lambda r: f"CD-CEAP-TOTAL-{r['ano']}-{r['deputado_id']}", url, "ceap_total")
            self.finish_run(run, len(registros), source)
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            raise
        total = sum(Decimal(r["valor"]) for r in registros)
        self.stdout.write(f"Cota {ano}: {len(registros)} deputados, total R$ {total:,.2f}.")
