"""Coleta Presidente, Vice e Ministros de Estado (Executivo federal).

Fonte oficial: página "Ministros e Ministras" do Planalto (gov.br),
acessível sem chave — confirmada respondendo HTTP 200 em 2026-12-19.
Não há API JSON estável conhecida para esse cadastro; a página HTML
oficial é parseada defensivamente (cargo -> nome) e a coleta falha de
forma clara se o padrão sumir, em vez de gravar dado inventado.
Presidente e Vice vêm de cadastro oficial revisado (mesma página do
Planalto), com data de revisão explícita.
"""

import html
import re
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from core.models import Entity, PublicRole
from core.roster_collection import RosterCollector, fetch_text

PAGE_URL = "https://www.gov.br/planalto/pt-br/conheca-a-presidencia/ministros-e-ministras"
REVIEWED_AT = "2026-12-19"

# Cadastro oficial revisado (Planalto), conferido em REVIEWED_AT.
HEAD_OF_GOVERNMENT = (
    {"name": "Luiz Inácio Lula da Silva", "role_name": "Presidente da República",
     "party": "PT", "valid_from": date(2023, 1, 1)},
    {"name": "Geraldo José Rodrigues Alckmin Filho", "role_name": "Vice-Presidente da República",
     "party": "PSB", "valid_from": date(2023, 1, 1)},
)

ROLE_RE = re.compile(r"^(Ministr[oa] de Estado|Advocacia-Geral da União|Controladoria-Geral da União)\b")


def parse_ministers(page_html):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page_html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "\n", text)
    lines = [html.unescape(line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    ministers = []
    for index, line in enumerate(lines):
        if ROLE_RE.match(line) and index + 1 < len(lines):
            name = lines[index + 1]
            if len(name) < 5 or ROLE_RE.match(name):
                continue
            ministers.append({"role_name": line, "name": name})
    # Deduplica preservando ordem (a página repete cargos em menus).
    seen, unique = set(), []
    for item in ministers:
        key = (item["role_name"], item["name"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


class Command(RosterCollector, BaseCommand):
    help = "Coleta Presidente, Vice e Ministros de Estado do Planalto (gov.br)."
    source_name = "Presidência da República — Executivo federal (Planalto)"
    publisher = "Presidência da República"
    description = "Presidente, Vice-Presidente e Ministros de Estado conforme página oficial do Planalto."
    base_url = PAGE_URL

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=60)
        parser.add_argument("--sem-ministros", action="store_true",
                            help="Coleta só Presidente e Vice (cadastro revisado).")

    def handle(self, *args, **options):
        records = [{
            **item,
            "entity_type": Entity.Type.PERSON,
            "identifier": f"{item['name']}|{item['role_name']}",
            "identifier_issuer": "Planalto — Executivo federal",
            "entity_description": "Autoridade do Executivo federal conforme Planalto.",
            "organization": "Presidência da República",
            "role_category": PublicRole.Category.ELECTED_MANDATE,
            "source_url": PAGE_URL,
            "reviewed_at": REVIEWED_AT,
            "external_id": f"EXECUTIVO:{item['role_name']}",
        } for item in HEAD_OF_GOVERNMENT]
        if not options["sem_ministros"]:
            ministers = parse_ministers(fetch_text(PAGE_URL, options["timeout"]))
            if len(ministers) < 10:
                raise CommandError(
                    f"Página do Planalto retornou só {len(ministers)} ministros; "
                    "layout pode ter mudado. Nada foi gravado."
                )
            records += [{
                **item,
                "entity_type": Entity.Type.PERSON,
                "identifier": f"{item['name']}|{item['role_name']}",
                "identifier_issuer": "Planalto — Executivo federal",
                "entity_description": "Ministro de Estado conforme Planalto.",
                "organization": "Presidência da República",
                "role_category": PublicRole.Category.POLITICAL_APPOINTMENT,
                "party": "",
                "source_url": PAGE_URL,
                "external_id": f"EXECUTIVO:{item['role_name']}",
            } for item in ministers]
        self.run_collection(records, "Executivo federal")
