#!/usr/bin/env python3
"""Diagnóstico do CSV oficial da Cota Parlamentar (sem dados pessoais na saída)."""
import csv, io, sys, tempfile, urllib.request, zipfile
from collections import Counter

ano = sys.argv[1] if len(sys.argv) > 1 else "2026"
url = f"https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip"
req = urllib.request.Request(url, headers={"User-Agent": "NEXO-OpenData/0.3"})
with tempfile.NamedTemporaryFile(suffix=".zip") as f:
    f.write(urllib.request.urlopen(req, timeout=240).read()); f.flush()
    with zipfile.ZipFile(f.name) as z:
        nome = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        txt = io.TextIOWrapper(z.open(nome), encoding="utf-8-sig", newline="")
        rd = csv.DictReader(txt, delimiter=";")
        print("colunas:", rd.fieldnames)
        n = neg = 0
        formatos = Counter(); exemplos = []
        por_tipo = Counter()
        for row in rd:
            n += 1
            v = (row.get("vlrLiquido") or "").strip()
            formatos["virgula" if "," in v else ("ponto" if "." in v else "inteiro/vazio")] += 1
            if v.startswith("-"):
                neg += 1
                por_tipo[(row.get("txtDescricao") or "")[:40]] += 1
                if len(exemplos) < 8:
                    exemplos.append({k: row.get(k) for k in ("txtDescricao", "vlrDocumento", "vlrGlosa", "vlrLiquido", "numMes", "indTipoDocumento") if k in row})
        print("linhas:", n, "negativas:", neg, "formatos:", dict(formatos))
        print("descrições mais comuns entre negativas:", por_tipo.most_common(6))
        for e in exemplos: print(e)
