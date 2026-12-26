"""Confere, na internet, os links de rastro que o NEXO monta (rodar no GitHub Actions).

Usa o snapshot publicado: para cada fonte pega até 3 registros, monta o rastro e testa
(1) o dado exato (API) — prova que o registro existe na fonte;
(2) a página de leitura — prova que o endereço responde.
Páginas feitas em JavaScript respondem 200 mesmo para endereços errados; por isso o
teste do dado exato (quando existe) é o que vale como prova de existência.
"""
import json, os, sys, urllib.request, urllib.error

sys.path.insert(0, "backend")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nexo.settings")
import django  # noqa: E402

django.setup()
from core.models import Evidence, Source  # noqa: E402
from core.rastro import montar_rastro  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 NEXO-verificador", "Accept": "text/html,application/json,*/*"}


def testar(url):
    if not url:
        return None
    import time
    time.sleep(1.5)
    for tentativa in range(2):
        resultado = _pedir(url)
        if resultado["status"] != 0:
            break
        time.sleep(4)
    return resultado


def _pedir(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return {"status": r.status, "tipo": r.headers.get("Content-Type", "")[:60]}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "tipo": ""}
    except Exception as e:  # rede, tempo, TLS
        return {"status": 0, "erro": str(e)[:120]}


saida = []
for fonte in Source.objects.all():
    for ev in Evidence.objects.filter(source=fonte).select_related("source").order_by("collected_at")[:3]:
        r = montar_rastro(ev)
        item = {
            "fonte": fonte.name, "id": r["id_na_fonte"], "tipo_link": r["tipo_link"],
            "pagina_url": r["pagina_url"], "dado_url": r["dado_url"],
            "pagina": testar(r["pagina_url"]), "dado": testar(r["dado_url"]),
        }
        saida.append(item)
        print(json.dumps(item, ensure_ascii=False))
ok = [i for i in saida if (i["pagina"] or i["dado"]) and all(x is None or x["status"] == 200 for x in (i["pagina"], i["dado"]))]
print(f"\nRESUMO: {len(ok)} de {len(saida)} registros com todos os links respondendo 200")
for i in saida:
    if i not in ok:
        print("PROBLEMA:", i["fonte"], i["id"], "página:", i["pagina"], "dado:", i["dado"])
