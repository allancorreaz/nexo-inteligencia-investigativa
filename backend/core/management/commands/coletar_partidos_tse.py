"""Coleta partidos políticos registrados no TSE.

Fonte oficial: página "Partidos políticos registrados no TSE"
(tse.jus.br), com sigla, nome, deferimento, presidente nacional e
número de legenda. O portal responde HTTP 403 a acesso automatizado
(confirmado em 2026-12-19) e os Dados Abertos do TSE (CKAN) não têm
dataset estável dessa lista; por isso usa-se cadastro oficial revisado
manualmente a partir da página do TSE, com URL e data de revisão.
Atualizar quando houver novo registro/fusão, conferindo no portal.
"""

from datetime import date

from django.core.management.base import BaseCommand

from core.models import Entity
from core.roster_collection import RosterCollector

SOURCE_URL = "https://www.tse.jus.br/partidos/partidos-registrados-no-tse"
REVIEWED_AT = "2026-12-19"

# (sigla, nome, deferimento, presidente nacional, número de legenda)
# Conferido na página oficial do TSE em REVIEWED_AT.
PARTIES = (
    ("MDB", "Movimento Democrático Brasileiro", date(1981, 6, 30), "LUIZ FELIPE BALEIA TENUTO ROSSI", 15),
    ("PDT", "Partido Democrático Trabalhista", date(1981, 11, 10), "CARLOS ROBERTO LUPI", 12),
    ("PT", "Partido dos Trabalhadores", date(1982, 2, 11), "EDSON ANTONIO EDINHO DA SILVA", 13),
    ("PCdoB", "Partido Comunista do Brasil", date(1988, 6, 23), "NÁDIA CAMPEÃO", 65),
    ("PSB", "Partido Socialista Brasileiro", date(1988, 7, 1), "JOÃO HENRIQUE DE ANDRADE LIMA CAMPOS", 40),
    ("PSDB", "Partido da Social Democracia Brasileira", date(1989, 8, 24), "AÉCIO NEVES DA CUNHA", 45),
    ("AGIR", "Agir", date(1990, 2, 22), "DANIEL S. TOURINHO", 36),
    ("MOBILIZA", "Mobilização Nacional", date(1990, 10, 25), "ANTONIO CARLOS BOSCO MASSAROLLO", 33),
    ("CIDADANIA", "Cidadania", date(1992, 3, 19), "ALEX SPINELLI MANENTE", 23),
    ("PV", "Partido Verde", date(1993, 9, 30), "JOSÉ LUIZ DE FRANÇA PENNA", 43),
    ("AVANTE", "Avante", date(1994, 10, 11), "LUIS HENRIQUE DE OLIVEIRA RESENDE", 70),
    ("PP", "Progressistas", date(1995, 11, 16), "CIRO NOGUEIRA LIMA FILHO", 11),
    ("PSTU", "Partido Socialista dos Trabalhadores Unificado", date(1995, 12, 19), "JOSÉ MARIA DE ALMEIDA", 16),
    ("PCB", "Partido Comunista Brasileiro", date(1996, 5, 9), "EDMILSON SILVA COSTA", 21),
    ("PRTB", "Partido Renovador Trabalhista Brasileiro", date(1997, 2, 18), "LEONARDO ALVES DE ARAÚJO", 28),
    ("DC", "Democracia Cristã", date(1997, 8, 5), "JOÃO CALDAS DA SILVA", 27),
    ("PCO", "Partido da Causa Operária", date(1997, 9, 30), "RUI COSTA PIMENTA", 29),
    ("PODE", "Podemos", date(1997, 10, 2), "RENATA HELLMEISTER DE ABREU", 20),
    ("REPUBLICANOS", "Republicanos", date(2005, 8, 25), "MARCOS ANTONIO PEREIRA", 10),
    ("PSOL", "Partido Socialismo e Liberdade", date(2005, 9, 15), "PAULA BERMUDES MORAES CORADI", 50),
    ("PL", "Partido Liberal", date(2006, 12, 19), "VALDEMAR COSTA NETO", 22),
    ("PSD", "Partido Social Democrático", date(2011, 9, 27), "FLÁVIO CASTELLI CHUERY", 55),
    ("SOLIDARIEDADE", "Solidariedade", date(2013, 9, 24), "PAULO PEREIRA DA SILVA", 77),
    ("NOVO", "Partido Novo", date(2015, 9, 15), "EDUARDO RODRIGO FERNANDES RIBEIRO", 30),
    ("REDE", "Rede Sustentabilidade", date(2015, 9, 22), "PAULO ROBERTO LAMAC JUNIOR", 18),
    ("DEMOCRATA", "Democrata", date(2015, 9, 29), "SUÊD HAIDAR NOGUEIRA", 35),
    ("UP", "Unidade Popular", date(2019, 12, 10), "LEONARDO PERICLES VIEIRA ROQUE", 80),
    ("UNIÃO", "União Brasil", date(2022, 2, 8), "ANTÔNIO EDUARDO GONÇALVES DE RUEDA", 44),
    ("PRD", "Partido Renovação Democrática", date(2023, 11, 9), "OVASCO ROMA ALTIMARI RESENDE", 25),
    ("MISSÃO", "Partido Missão", date(2025, 11, 4), "RENAN ANTONIO FERREIRA DOS SANTOS", 14),
)


class Command(RosterCollector, BaseCommand):
    help = "Coleta partidos registrados no TSE (cadastro oficial revisado)."
    source_name = "TSE — Partidos políticos registrados"
    publisher = "Tribunal Superior Eleitoral"
    description = "Partidos registrados no TSE: sigla, nome, deferimento, presidente nacional e número de legenda."
    base_url = SOURCE_URL

    def handle(self, *args, **options):
        records = [{
            "name": f"{nome} ({sigla})",
            "sigla": sigla,
            "party_name": nome,
            "registration_date": deferimento.isoformat(),
            "president_name": presidente,
            "ballot_number": numero,
            "entity_type": Entity.Type.OTHER,
            "identifier": f"TSE-PARTIDO:{numero}:{sigla}",
            "identifier_issuer": "TSE — Número de legenda",
            "entity_description": "Partido político registrado no TSE.",
            "source_url": SOURCE_URL,
            "reviewed_at": REVIEWED_AT,
            "external_id": f"TSE-PARTIDO:{numero}",
        } for sigla, nome, deferimento, presidente, numero in PARTIES]
        self.run_collection(records, "Partidos TSE")
