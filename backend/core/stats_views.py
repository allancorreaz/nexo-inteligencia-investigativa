"""Aggregated, honest statistics for the dashboard charts.

Everything here is computed only from records already stored in NEXO.
When a dimension (city, party, spending, propositions) has no collected
data, the response returns an empty series plus an explanation of what
still needs to be collected -- numbers are never invented.

Scanning evidence metadata is bounded (MAX_EVIDENCE_SCAN) so the free
infrastructure is not exhausted; the response reports how many records
were scanned and whether the scan was truncated.
"""

from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation

from django.db.models import Count
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Alert, Entity, Evidence, InvestigationCase, PublicRole, Source

MAX_EVIDENCE_SCAN = 60000
TOP_LIMIT = 12

CAMARA_SEATS = 513  # cadeiras da Câmara dos Deputados (fato oficial, não estimado)
PARTY_KEYS = ("partido", "party", "sg_partido", "siglaPartido", "sgPartido", "SG_PARTIDO")
CITY_KEYS = ("municipio", "cidade", "municipality", "nomeMunicipio", "NM_MUNICIPIO")
UF_KEYS = ("uf", "sg_uf", "siglaUf", "SG_UF", "uf_candidato")

PROPOSITION_TYPES = {
    "PL": ("Projeto de Lei", "Se for aprovado nas duas Casas e sancionado, vira lei ordinária e passa a valer para toda a população atingida pelo texto."),
    "PLP": ("Projeto de Lei Complementar", "Se aprovado por maioria absoluta nas duas Casas e sancionado, vira lei complementar, usada para detalhar temas que a Constituição manda regulamentar."),
    "PEC": ("Proposta de Emenda à Constituição", "Se aprovada em dois turnos, por 3/5 dos votos em cada Casa, muda o texto da Constituição. Não precisa de sanção do presidente."),
    "MPV": ("Medida Provisória", "Já tem força de lei desde a edição pelo presidente, mas perde a validade se o Congresso não aprovar no prazo constitucional."),
    "PDL": ("Projeto de Decreto Legislativo", "Se aprovado, decide matéria de competência exclusiva do Congresso, sem sanção do presidente."),
    "PRC": ("Projeto de Resolução da Câmara", "Se aprovado, muda regras internas da Câmara dos Deputados."),
    "REQ": ("Requerimento", "Pedido formal dentro da Câmara (audiência, informação, urgência etc.); não cria lei por si só."),
    "PLV": ("Projeto de Lei de Conversão", "Texto que o Congresso aprova ao converter uma medida provisória em lei, podendo alterar o texto original."),
}


def _record(evidence_metadata):
    if isinstance(evidence_metadata, dict):
        for key in ("record", "summary"):  # metadata_only guarda os campos em "summary"
            record = evidence_metadata.get(key)
            if isinstance(record, dict) and record:
                return record
    return {}


def _first(record, keys):
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def _amount(value):
    if value in (None, ""):
        return Decimal("0")
    text = str(value).strip()
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return Decimal("0")
    return amount if amount.is_finite() else Decimal("0")


def _top(counter, limit=TOP_LIMIT):
    return [
        {"label": label, "value": value}
        for label, value in counter.most_common(limit)
        if label
    ]


def _party_of_role(role):
    metadata = role.metadata if isinstance(role.metadata, dict) else {}
    party = _first(metadata, PARTY_KEYS)
    if party:
        return party.upper()
    # Câmara collector encodes "Deputado Federal — PARTIDO/UF" in role_name.
    if "—" in role.role_name and "/" in role.role_name:
        tail = role.role_name.rsplit("—", 1)[-1].strip()
        candidate = tail.split("/")[0].strip()
        if candidate and "não informado" not in candidate.lower():
            return candidate.upper()
    return ""


def _alerts_by_city_and_party():
    """Count distinct alerts per municipality/UF and per party.

    City comes from the alert entities' municipality/state; party comes
    from public roles of the alert entities. Alerts without those links
    are reported as unattributed instead of being guessed.
    """
    city_counter = Counter()
    uf_counter = Counter()
    party_counter = Counter()
    alerts = (
        Alert.objects.prefetch_related(
            "entities__municipality__state",
            "entities__state",
            "entities__public_roles",
        )
        .order_by("-created_at")[:MAX_EVIDENCE_SCAN]
    )
    total = 0
    with_city = 0
    with_party = 0
    for alert in alerts:
        total += 1
        cities = set()
        ufs = set()
        parties = set()
        for entity in alert.entities.all():
            if entity.municipality_id:
                cities.add(f"{entity.municipality.name}/{entity.municipality.state.abbreviation}")
                ufs.add(entity.municipality.state.abbreviation)
            elif entity.state_id:
                ufs.add(entity.state.abbreviation)
            for role in entity.public_roles.all():
                party = _party_of_role(role)
                if party:
                    parties.add(party)
                metadata = role.metadata if isinstance(role.metadata, dict) else {}
                city = _first(metadata, CITY_KEYS)
                uf = _first(metadata, UF_KEYS).upper()
                if city:
                    cities.add(f"{city}/{uf}" if uf else city)
                if uf:
                    ufs.add(uf)
        if cities:
            with_city += 1
            city_counter.update(cities)
        if ufs:
            uf_counter.update(ufs)
        if parties:
            with_party += 1
            party_counter.update(parties)
    return {
        "alerts_scanned": total,
        "alerts_with_city": with_city,
        "alerts_with_party": with_party,
        "by_city": _top(city_counter),
        "by_uf": _top(uf_counter, 27),
        "by_party": _top(party_counter),
    }


def _cases_by_party_and_city():
    city_counter = Counter()
    party_counter = Counter()
    cases = InvestigationCase.objects.prefetch_related(
        "entities__municipality__state", "entities__public_roles"
    )
    total = 0
    for case in cases:
        total += 1
        cities = set()
        parties = set()
        for entity in case.entities.all():
            if entity.municipality_id:
                cities.add(f"{entity.municipality.name}/{entity.municipality.state.abbreviation}")
            for role in entity.public_roles.all():
                party = _party_of_role(role)
                if party:
                    parties.add(party)
        city_counter.update(cities)
        party_counter.update(parties)
    return {"cases_total": total, "by_city": _top(city_counter), "by_party": _top(party_counter)}


def _spending_series():
    """Election spending (TSE) and parliamentary-quota spending (Câmara).

    Aggregated by party and year from evidence metadata already stored.
    Returns empty series (with explanation) when nothing was imported.
    """
    election = defaultdict(Decimal)  # (party, year) -> despesas
    election_revenue = defaultdict(Decimal)
    public = defaultdict(Decimal)  # (party, year) -> cota parlamentar
    cota_deputies = set()
    cota_ufs = set()
    # Totais por deputado (arquivo oficial agregado) têm prioridade: cobrem todos os deputados.
    public_agg = defaultdict(Decimal)
    public_agg_deps = defaultdict(set)
    agg_deputies = set()
    agg_ufs = set()
    scanned = 0
    truncated = False
    queryset = (
        Evidence.objects.filter(source__name__icontains="Prestação de Contas")
        .values_list("metadata", flat=True)
        .order_by("-collected_at")
    )
    for metadata in queryset.iterator(chunk_size=1000):
        if scanned >= MAX_EVIDENCE_SCAN:
            truncated = True
            break
        scanned += 1
        record = _record(metadata)
        party = _first(record, PARTY_KEYS).upper()
        year = _first(record, ("ano", "ano_eleicao", "ANO_ELEICAO"))
        if not party or not year:
            continue
        family = str(record.get("familia") or "")
        if family.startswith("despesas"):
            election[(party, year)] += _amount(record.get("valor"))
        elif family == "receitas":
            election_revenue[(party, year)] += _amount(record.get("valor"))

    public_scanned = 0
    public_qs = (
        Evidence.objects.filter(source__name__icontains="Cota Parlamentar")
        .values_list("metadata", flat=True)
        .order_by("-collected_at")
    )
    for metadata in public_qs.iterator(chunk_size=1000):
        if public_scanned >= MAX_EVIDENCE_SCAN:
            truncated = True
            break
        public_scanned += 1
        record = _record(metadata)
        party = _first(record, PARTY_KEYS).upper()
        year = _first(record, ("ano", "numAno", "anoDocumento"))
        if record.get("agregado"):
            value = _amount(record.get("valor"))
            if party and year and value:
                public_agg[(party, year)] += value
                if record.get("deputado_id"):
                    public_agg_deps[(party, year)].add(str(record["deputado_id"]))
            if record.get("deputado_id"):
                agg_deputies.add(str(record["deputado_id"]))
                if record.get("uf"):
                    agg_ufs.add(str(record["uf"]).upper())
            continue
        value = _amount(
            record.get("valor")
            or record.get("vlrLiquido")
            or record.get("vlrDocumento")
            or record.get("valorDocumento")
        )
        if party and year and value:
            public[(party, year)] += value
        deputy = record.get("deputado_id") or record.get("ideCadastro") or record.get("numeroDeputadoID")
        if deputy:
            cota_deputies.add(str(deputy))
            uf = record.get("uf") or record.get("siglaUf") or record.get("sgUF")
            if uf:
                cota_ufs.add(str(uf).upper())

    if agg_deputies:
        public, cota_deputies, cota_ufs = public_agg, agg_deputies, agg_ufs

    def series(totals, deputies_by_key=None):
        by_party = defaultdict(list)
        for (party, year), total in sorted(totals.items()):
            by_party[party].append({"year": year, "total": str(total.quantize(Decimal("0.01")))})
        ranked = sorted(
            by_party.items(),
            key=lambda item: sum(Decimal(point["total"]) for point in item[1]),
            reverse=True,
        )[:TOP_LIMIT]
        result = []
        for party, points in ranked:
            enriched = []
            previous = None
            for point in points:
                total = Decimal(point["total"])
                growth = None
                if previous not in (None, Decimal("0")):
                    growth = str(((total - previous) / previous * 100).quantize(Decimal("0.1")))
                extra = {}
                if deputies_by_key:
                    count = len(deputies_by_key.get((party, point["year"]), ()))
                    if count:
                        extra = {
                            "deputies": count,
                            "average_per_deputy": str((total / count).quantize(Decimal("0.01"))),
                        }
                enriched.append({**point, **extra, "growth_percent_vs_previous_year": growth})
                previous = total
            result.append({"party": party, "points": enriched})
        return result

    return {
        "election_spending_by_party_year": series(election),
        "election_revenue_by_party_year": series(election_revenue),
        "public_spending_by_party_year": series(public, public_agg_deps if agg_deputies else None),
        "public_spending_coverage": {
            "deputies_with_data": len(cota_deputies),
            # O arquivo oficial inclui suplentes que assumiram no ano; o total nunca fica abaixo das cadeiras.
            "deputies_total": max(CAMARA_SEATS, len(cota_deputies)),
            "percent": min(100.0, round(len(cota_deputies) / CAMARA_SEATS * 100, 1)),
            "ufs": sorted(cota_ufs),
        },
        "records_scanned": scanned + public_scanned,
        "scan_truncated": truncated,
        "note": (
            "Gastos de eleição vêm da prestação de contas do TSE já importada "
            "(importar_financas_tse); gastos públicos aqui são a cota parlamentar "
            "da Câmara já coletada (coletar_camara_deputados/coletar_camara_bulk). "
            "Série vazia significa que essa coleta ainda não foi feita — nenhum "
            "valor é estimado."
        ),
    }


def _explain_proposition(record, evidence):
    sigla = _first(record, ("tipo", "siglaTipo", "sigla_tipo")).upper()
    number = _first(record, ("numero", "numProposicao"))
    year = _first(record, ("ano", "anoProposicao"))
    ementa = _first(record, ("ementa", "txtEmenta", "descricao"))
    status = _first(
        record,
        ("ultimoStatus_descricaoSituacao", "situacao", "descricaoSituacao", "ultimoStatus_descricaoTramitacao"),
    )
    author = _first(record, ("deputado_nome", "autor", "nomeAutor"))
    type_name, effect = PROPOSITION_TYPES.get(
        sigla,
        ("Proposição legislativa", "Se for aprovada, o efeito depende do tipo e do texto final aprovado; confira a ementa e o inteiro teor na fonte oficial."),
    )
    title = " ".join(part for part in [sigla, f"{number}/{year}" if number and year else number] if part).strip()
    lowered = status.lower()
    if any(word in lowered for word in ("arquivad", "rejeitad", "prejudicad")):
        next_step = "Pela situação registrada, ela não está avançando agora; só volta a tramitar se houver recurso ou desarquivamento formal."
    elif any(word in lowered for word in ("sancion", "transformad", "promulgad", "lei")):
        next_step = "Pela situação registrada, o processo legislativo já foi concluído; vale conferir a lei publicada e sua vigência."
    elif "senado" in lowered:
        next_step = "Está no Senado: precisa ser aprovada lá também; se mudar o texto, volta para a Câmara."
    elif "comiss" in lowered or "relator" in lowered:
        next_step = "Está em análise em comissão/relatoria: ainda pode ser alterada antes de ir a votação."
    elif "plen" in lowered or "pauta" in lowered or "votação" in lowered or "votacao" in lowered:
        next_step = "Está perto de votação em plenário; depois ainda precisa passar pela outra Casa (e sanção, quando cabível)."
    else:
        next_step = "Situação detalhada não coletada: confira a tramitação atual na página oficial da Câmara antes de concluir qualquer coisa."
    return {
        "evidence_id": str(evidence.id),
        "title": title or "Proposição sem identificação coletada",
        "type": sigla,
        "type_name": type_name,
        "ementa": ementa,
        "author": author,
        "status": status,
        "presented_at": _first(record, ("data_apresentacao", "dataApresentacao")),
        "source_url": evidence.source_url or _first(record, ("uri", "url_inteiro_teor", "urlInteiroTeor")),
        "plain_explanation": {
            "what_it_is": f"É um(a) {type_name}. A ementa oficial diz: “{ementa}”" if ementa else f"É um(a) {type_name}; a ementa não foi coletada.",
            "what_changes_if_approved": effect,
            "who_is_affected": "Quem é afetado depende do texto final; a ementa acima é o resumo oficial do tema. O NEXO não infere impacto além do que a fonte publica.",
            "next_step": next_step,
        },
    }


def _camara_propositions(limit=12):
    queryset = (
        Evidence.objects.filter(source__name__icontains="Proposições")
        .order_by("-collected_at")[: limit * 4]
    )
    items = []
    seen = set()
    for evidence in queryset:
        record = _record(evidence.metadata)
        if not record:
            continue
        key = _first(record, ("proposicao_id", "id")) or evidence.external_id
        if key in seen:
            continue
        seen.add(key)
        items.append(_explain_proposition(record, evidence))
        if len(items) >= limit:
            break
    return items


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stats_overview(request):
    """Chart-ready aggregates over stored data only (see module docstring)."""
    severity = {
        row["severity"]: row["total"]
        for row in Alert.objects.values("severity").annotate(total=Count("id"))
    }
    by_rule = [
        {"label": row["rule__name"] or row["rule__key"], "value": row["total"]}
        for row in Alert.objects.values("rule__name", "rule__key")
        .annotate(total=Count("id"))
        .order_by("-total")[:TOP_LIMIT]
    ]
    by_source = [
        {"label": row["evidence__source__name"], "value": row["total"]}
        for row in Alert.objects.values("evidence__source__name")
        .annotate(total=Count("id", distinct=True))
        .order_by("-total")[:TOP_LIMIT]
        if row["evidence__source__name"]
    ]
    entities_by_type = [
        {"label": row["entity_type"], "value": row["total"]}
        for row in Entity.objects.values("entity_type").annotate(total=Count("id")).order_by("-total")
    ]
    roles_by_category = [
        {"label": row["category"], "value": row["total"]}
        for row in PublicRole.objects.values("category").annotate(total=Count("id")).order_by("-total")[:TOP_LIMIT]
    ]
    sources_overview = []
    for row in (
        Source.objects.values("id", "name", "status", "publisher", "base_url")
        .annotate(total=Count("evidence"))
        .order_by("-total", "name")
    ):
        exemplo = (
            Evidence.objects.filter(source_id=row["id"])
            .exclude(source_url="")
            .order_by("-collected_at")
            .values("source_url", "sha256", "collected_at", "external_id")
            .first()
        )
        sources_overview.append({
            "name": row["name"], "status": row["status"], "evidences": row["total"],
            "publisher": row["publisher"], "base_url": row["base_url"],
            "example": {
                "url": exemplo["source_url"], "sha256": exemplo["sha256"],
                "collected_at": exemplo["collected_at"].isoformat(), "external_id": exemplo["external_id"],
            } if exemplo else None,
        })
    geo_party = _alerts_by_city_and_party()
    cases = _cases_by_party_and_city()
    propositions = _camara_propositions()
    return Response(
        {
            "generated_at": timezone.now().isoformat(),
            "alerts": {
                "by_severity": [
                    {"label": label, "value": severity.get(key, 0)}
                    for key, label in (("high", "Alta"), ("medium", "Média"), ("low", "Baixa"), ("info", "Informativa"))
                ],
                "by_rule": by_rule,
                "by_source": by_source,
                "by_city": geo_party["by_city"],
                "by_uf": geo_party["by_uf"],
                "by_party": geo_party["by_party"],
                "coverage": {
                    "alerts_scanned": geo_party["alerts_scanned"],
                    "alerts_with_city": geo_party["alerts_with_city"],
                    "alerts_with_party": geo_party["alerts_with_party"],
                    "note": (
                        "Cidade/partido só são contados quando a entidade do alerta "
                        "tem município ou cargo público com partido coletados. "
                        "Alerta é sinal para revisão humana, não prova de irregularidade."
                    ),
                },
            },
            "cases": cases,
            "sources_overview": sources_overview,
            "entities_by_type": entities_by_type,
            "public_roles_by_category": roles_by_category,
            "spending": _spending_series(),
            "camara_propositions": propositions,
            "camara_note": (
                "Proposições coletadas da Câmara (coletar_camara_deputados "
                "--include-proposicoes ou coletar_camara_bulk). Explicação gerada "
                "por regras a partir de tipo/ementa/situação oficiais, sem opinião. "
                "Lista vazia = coleta ainda não feita."
            ),
        }
    )
