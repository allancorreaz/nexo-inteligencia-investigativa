#!/usr/bin/env python3
"""Confere automaticamente cada notícia de web/noticias.json.

Regras (todas precisam passar para o selo "fonte conferida"):
  1. O link é https e o domínio é de um órgão oficial permitido.
  2. A página responde 200.
  3. O texto da página contém o nome da operação (ou a palavra-chave do item).
Resultado em web/noticias-validacao.json. Não altera as notícias.
"""
import json
import re
import ssl
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parent.parent / "web"
PERMITIDOS = ("gov.br", "mpf.mp.br", "camara.leg.br", "senado.leg.br", "tcu.gov.br")


def norm(t):
    t = unicodedata.normalize("NFD", t or "")
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn").lower())


def dominio_ok(url):
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == d or host.endswith("." + d) for d in PERMITIDOS)


def palavra_chave(item):
    m = re.search(r"Opera[cç][aã]o\s+([A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ]+(?:\s+[A-ZÁÉÍÓÚ][\wÀ-ÿ]+)?)", item["titulo"])
    return norm(m.group(1)) if m else norm(item["titulo"].split(":")[0])


def buscar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "NEXO-Validador/1.0 (+https://github.com/allancorreaz/nexo-inteligencia-investigativa)"})
    with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()) as r:
        return r.status, r.read(2_000_000).decode("utf-8", "replace")


def validar(item):
    url = item.get("url", "")
    if not dominio_ok(url):
        return {"ok": False, "motivo": "domínio fora da lista de órgãos oficiais"}
    try:
        status, corpo = buscar(url)
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "motivo": f"a página respondeu {e.code}"}
    except Exception as e:  # rede, TLS, tempo esgotado
        return {"ok": False, "motivo": f"não foi possível acessar ({type(e).__name__})"}
    if status != 200:
        return {"ok": False, "status": status, "motivo": f"a página respondeu {status}"}
    chave = palavra_chave(item)
    if chave and chave not in norm(corpo):
        return {"ok": False, "status": 200, "motivo": f"a página não menciona “{chave}”"}
    return {"ok": True, "status": 200, "motivo": "página oficial acessível e confere com o título"}


def main():
    dados = json.loads((RAIZ / "noticias.json").read_text(encoding="utf-8"))
    saida = {"validado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "itens": {}}
    for it in dados["itens"]:
        saida["itens"][it["id"]] = validar(it)
        print(it["id"], saida["itens"][it["id"]])
    (RAIZ / "noticias-validacao.json").write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    falhas = [k for k, v in saida["itens"].items() if not v["ok"]]
    if falhas:
        print("Sem conferência:", ", ".join(falhas), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
