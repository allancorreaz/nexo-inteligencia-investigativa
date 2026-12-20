"""Coleta a composição do Supremo Tribunal Federal (STF).

Fonte oficial: portal.stf.jus.br (composição institucional). O portal
responde HTTP 403 a acesso automatizado (confirmado em 2026-12-19) e
não há API pública estável conhecida; por isso este coletor usa
cadastro oficial revisado manualmente a partir da página institucional
do STF, com URL de origem e data de revisão explícitas. Atualizar a
lista abaixo quando houver posse/aposentadoria, conferindo no portal.
Somente ministros em exercício; nenhuma informação privada.
"""

from datetime import date

from django.core.management.base import BaseCommand

from core.models import Entity, PublicRole
from core.roster_collection import RosterCollector

SOURCE_URL = "https://portal.stf.jus.br/institucional/ministros/"
REVIEWED_AT = "2026-12-19"

# Composição conferida na página institucional do STF em REVIEWED_AT.
# valid_from = data da posse publicada pelo STF. Uma cadeira vaga
# (saída de Luís Roberto Barroso) não gera registro.
MINISTERS = (
    ("Edson Fachin", "Ministro do STF — Presidente", date(2015, 6, 16)),
    ("Alexandre de Moraes", "Ministro do STF — Vice-Presidente", date(2017, 3, 22)),
    ("Gilmar Mendes", "Ministro do STF — Decano", date(2002, 6, 20)),
    ("Cármen Lúcia", "Ministra do STF", date(2006, 6, 21)),
    ("Dias Toffoli", "Ministro do STF", date(2009, 10, 23)),
    ("Luiz Fux", "Ministro do STF", date(2011, 3, 3)),
    ("Nunes Marques", "Ministro do STF", date(2020, 11, 5)),
    ("André Mendonça", "Ministro do STF", date(2021, 12, 16)),
    ("Cristiano Zanin", "Ministro do STF", date(2023, 8, 3)),
    ("Flávio Dino", "Ministro do STF", date(2024, 2, 22)),
)


class Command(RosterCollector, BaseCommand):
    help = "Coleta ministros do STF (cadastro oficial revisado do portal do STF)."
    source_name = "Supremo Tribunal Federal — Composição (ministros)"
    publisher = "Supremo Tribunal Federal"
    description = "Ministros do STF em exercício conforme página institucional oficial."
    base_url = SOURCE_URL

    def handle(self, *args, **options):
        records = [{
            "name": name,
            "role_name": role,
            "valid_from": valid_from,
            "entity_type": Entity.Type.PERSON,
            "identifier": f"{name}|STF",
            "identifier_issuer": "STF — Composição institucional",
            "entity_description": "Ministro do Supremo Tribunal Federal em exercício.",
            "organization": "Supremo Tribunal Federal",
            "role_category": PublicRole.Category.PUBLIC_FUNCTION,
            "party": "",
            "source_url": SOURCE_URL,
            "reviewed_at": REVIEWED_AT,
            "external_id": f"STF:{name}",
        } for name, role, valid_from in MINISTERS]
        self.run_collection(records, "STF")
