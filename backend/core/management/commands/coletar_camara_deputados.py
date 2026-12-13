import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload, canonical_json_bytes
from core.models import (
    Entity,
    EntityIdentifier,
    Evidence,
    IngestionRun,
    PublicRole,
    Relationship,
    Source,
)


API_BASE = "https://dadosabertos.camara.leg.br/api/v2"
SOURCE_DEPUTIES = "Câmara dos Deputados — Parlamentares e mandatos"
SOURCE_EXPENSES = "Câmara dos Deputados — Cota Parlamentar"
SOURCE_PROPOSITIONS = "Câmara dos Deputados — Proposições"
CONNECTOR_VERSION = "1.0.0"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")


class Command(BaseCommand):
    help = (
        "Coleta deputados federais, mandatos documentados, despesas da cota parlamentar "
        "e, opcionalmente, proposições de autoria."
    )

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int, required=True, help="Ano das despesas parlamentares.")
        parser.add_argument("--legislatura", type=int)
        parser.add_argument("--uf")
        parser.add_argument("--max-deputados", type=int, default=0, help="0 = todos os deputados da legislatura.")
        parser.add_argument("--min-deputados", type=int, default=0, help="Mínimo esperado para considerar a coleta nacional válida.")
        parser.add_argument("--max-paginas-deputados", type=int, default=30)
        parser.add_argument("--max-paginas-despesas", type=int, default=20)
        parser.add_argument("--include-proposicoes", action="store_true")
        parser.add_argument("--max-paginas-proposicoes", type=int, default=10)
        parser.add_argument("--delay", type=float, default=0.15)

    def handle(self, *args, **options):
        if not 2000 <= options["ano"] <= 2100:
            raise CommandError("--ano inválido.")
        if options["max_deputados"] < 0 or options["min_deputados"] < 0:
            raise CommandError("Limites de deputados não podem ser negativos.")
        for name in ("max_paginas_deputados", "max_paginas_despesas", "max_paginas_proposicoes"):
            if not 1 <= options[name] <= 100:
                raise CommandError(f"--{name.replace('_', '-')} deve ficar entre 1 e 100.")
        if options["delay"] < 0 or options["delay"] > 10:
            raise CommandError("--delay deve ficar entre 0 e 10 segundos.")
        uf = (options.get("uf") or "").strip().upper()
        if uf and not re.fullmatch(r"[A-Z]{2}", uf):
            raise CommandError("--uf deve ser uma sigla de dois caracteres.")

        legislature_id = options.get("legislatura") or self.resolve_current_legislature(options["delay"])
        legislature = self.fetch_json(f"/legislaturas/{legislature_id}", {})
        legislature_data = self.extract_single(legislature)
        legislature_start = self.normalize_date(legislature_data.get("dataInicio"))
        legislature_end = self.normalize_date(legislature_data.get("dataFim"))

        deputies_source = self.get_source(
            SOURCE_DEPUTIES,
            "Parlamentares em exercício e mandatos da Câmara, identificados pelo código oficial do deputado.",
            "https://dadosabertos.camara.leg.br/swagger/api.html",
        )
        expenses_source = self.get_source(
            SOURCE_EXPENSES,
            "Despesas da Cota para Exercício da Atividade Parlamentar, com minimização de dados pessoais de fornecedores.",
            "https://dadosabertos.camara.leg.br/swagger/api.html",
        )
        propositions_source = self.get_source(
            SOURCE_PROPOSITIONS,
            "Proposições legislativas de autoria de deputados federais.",
            "https://dadosabertos.camara.leg.br/swagger/api.html",
        )

        runs = {
            "deputies": self.create_run(deputies_source),
            "expenses": self.create_run(expenses_source),
        }
        if options["include_proposicoes"]:
            runs["propositions"] = self.create_run(propositions_source)

        counts = {
            "deputies_seen": 0, "deputies_created": 0,
            "expenses_seen": 0, "expenses_created": 0,
            "propositions_seen": 0, "propositions_created": 0,
        }
        try:
            query = {"idLegislatura": legislature_id}
            if uf:
                query["siglaUf"] = uf
            deputies = self.fetch_pages(
                "/deputados", query, options["max_paginas_deputados"], options["delay"],
            )
            chamber = Entity.objects.filter(
                entity_type=Entity.Type.PUBLIC_BODY,
                name="Câmara dos Deputados",
            ).first()
            if chamber is None:
                chamber = Entity.objects.create(
                    entity_type=Entity.Type.PUBLIC_BODY,
                    name="Câmara dos Deputados",
                    description="Órgão legislativo federal da União.",
                )

            for deputy in deputies:
                if options["max_deputados"] and counts["deputies_seen"] >= options["max_deputados"]:
                    break
                deputy_id = str(deputy.get("id") or "").strip()
                deputy_name = str(deputy.get("nome") or "").strip()
                if not deputy_id or not deputy_name:
                    continue
                counts["deputies_seen"] += 1
                deputy_record = {
                    "deputado_id": deputy_id,
                    "nome": deputy_name[:300],
                    "partido": str(deputy.get("siglaPartido") or "")[:40],
                    "uf": str(deputy.get("siglaUf") or "")[:2],
                    "legislatura": legislature_id,
                    "uri": str(deputy.get("uri") or ""),
                    "legislatura_inicio": legislature_start,
                    "legislatura_fim": legislature_end,
                    "periodo_individual": "Não inferido; datas referem-se à legislatura, não ao exercício individual.",
                }
                deputy_api_url = f"{API_BASE}/deputados/{urllib.parse.quote(deputy_id)}"
                deputy_evidence, created = self.save_evidence(
                    source=deputies_source,
                    run=runs["deputies"],
                    record=deputy_record,
                    source_url=deputy_api_url,
                    external_id=f"CD-DEPUTADO-{deputy_id}-L{legislature_id}",
                    connector="Câmara dos Deputados — Parlamentares",
                )
                counts["deputies_created"] += int(created)
                person = self.resolve_deputy(deputy_record, deputy_evidence)
                if person is None:
                    continue
                chamber.source_evidence.add(deputy_evidence)
                self.ensure_chamber_identifier(chamber, deputy_evidence)
                self.create_mandate(person, chamber, deputy_record, deputy_evidence)
                time.sleep(options["delay"])

                expenses_query = {"ano": options["ano"]}
                expense_records = self.fetch_pages(
                    f"/deputados/{urllib.parse.quote(deputy_id)}/despesas",
                    expenses_query,
                    options["max_paginas_despesas"],
                    options["delay"],
                )
                for expense in expense_records:
                    parsed = self.parse_expense(expense, deputy_record, options["ano"])
                    if parsed is None:
                        continue
                    counts["expenses_seen"] += 1
                    evidence, created = self.save_evidence(
                        source=expenses_source,
                        run=runs["expenses"],
                        record=parsed,
                        source_url=parsed["url_documento"] or (
                            f"{API_BASE}/deputados/{urllib.parse.quote(deputy_id)}/despesas"
                        ),
                        external_id=(
                            f"CD-DESPESA-{deputy_id}-{parsed['documento_id'] or hashlib.sha256(canonical_json_bytes(parsed)).hexdigest()[:20]}"
                        ),
                        connector="Câmara dos Deputados — Cota Parlamentar",
                    )
                    counts["expenses_created"] += int(created)
                    self.link_expense(person, parsed, evidence)

                if options["include_proposicoes"]:
                    proposition_records = self.fetch_pages(
                        "/proposicoes",
                        {"idDeputadoAutor": deputy_id},
                        options["max_paginas_proposicoes"],
                        options["delay"],
                    )
                    for proposition in proposition_records:
                        parsed = self.parse_proposition(proposition, deputy_record)
                        if parsed is None:
                            continue
                        counts["propositions_seen"] += 1
                        evidence, created = self.save_evidence(
                            source=propositions_source,
                            run=runs["propositions"],
                            record=parsed,
                            source_url=parsed["uri"] or f"{API_BASE}/proposicoes/{parsed['proposicao_id']}",
                            external_id=f"CD-PROPOSICAO-{parsed['proposicao_id']}",
                            connector="Câmara dos Deputados — Proposições",
                        )
                        counts["propositions_created"] += int(created)
                        self.link_proposition(person, parsed, evidence)

            if counts["deputies_seen"] < options["min_deputados"]:
                raise CommandError(
                    f"Coleta incompleta da Câmara: esperados pelo menos {options['min_deputados']} deputados, "
                    f"recebidos {counts['deputies_seen']}. Fontes não serão marcadas como ativas."
                )

            self.finish_run(runs["deputies"], counts["deputies_seen"], counts["deputies_created"])
            self.finish_run(runs["expenses"], counts["expenses_seen"], counts["expenses_created"])
            if "propositions" in runs:
                self.finish_run(
                    runs["propositions"],
                    counts["propositions_seen"],
                    counts["propositions_created"],
                )
            self.stdout.write(self.style.SUCCESS(
                f"Câmara concluída. Deputados: {counts['deputies_seen']}; "
                f"novas evidências de parlamentares: {counts['deputies_created']}; "
                f"despesas: {counts['expenses_seen']} ({counts['expenses_created']} novas); "
                f"proposições: {counts['propositions_seen']} ({counts['propositions_created']} novas)."
            ))
        except Exception as exc:
            for run in runs.values():
                run.status = IngestionRun.Status.FAILED
                run.error_summary = str(exc)[:4000]
                run.finished_at = timezone.now()
                run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta da Câmara dos Deputados: {exc}") from exc

    def get_source(self, name, description, url):
        source, _ = Source.objects.get_or_create(
            name=name,
            defaults={
                "publisher": "Câmara dos Deputados",
                "description": description,
                "base_url": url,
                "access_method": "rest_api",
                "expected_frequency": "Atualização diária pela API oficial.",
            },
        )
        return source

    @staticmethod
    def create_run(source):
        return IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )

    @staticmethod
    def finish_run(run, seen, created):
        run.status = IngestionRun.Status.SUCCEEDED
        run.records_seen = seen
        run.records_created = created
        run.finished_at = timezone.now()
        run.save(update_fields=["status", "records_seen", "records_created", "finished_at"])
        run.source.last_success_at = timezone.now()
        run.source.status = Source.Status.ACTIVE
        run.source.save(update_fields=["last_success_at", "status"])

    def fetch_json(self, path, params):
        url = path if path.startswith("http") else f"{API_BASE}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "NEXO-Inteligencia-Investigativa/1.0",
            },
        )
        payload = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=45) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                if exc.code in {429, 500, 502, 503, 504} and attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise CommandError(f"Falha HTTP {exc.code} na API da Câmara ({url}).") from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
                raise CommandError(f"Falha na API da Câmara ({url}): {exc}") from exc
        if not isinstance(payload, dict):
            raise CommandError(f"Resposta inesperada da API da Câmara: {url}")
        return payload

    def fetch_pages(self, path, filters, max_pages, delay):
        records = []
        for page in range(1, max_pages + 1):
            params = {"pagina": page, "itens": 100}
            params.update(filters)
            payload = self.fetch_json(path, params)
            page_records = payload.get("dados", [])
            if not isinstance(page_records, list):
                raise CommandError(f"Resposta sem lista 'dados' no endpoint {path}.")
            records.extend(item for item in page_records if isinstance(item, dict))
            if len(page_records) < 100:
                break
            time.sleep(delay)
        return records

    def resolve_current_legislature(self, delay):
        records = self.fetch_pages("/legislaturas", {}, 3, delay)
        today = date.today()
        for item in records:
            start = self.parse_date(item.get("dataInicio"))
            end = self.parse_date(item.get("dataFim"))
            if start and end and start <= today <= end:
                return int(item["id"])
        raise CommandError("Não foi possível identificar a legislatura atual na API da Câmara.")

    @staticmethod
    def extract_single(payload):
        data = payload.get("dados")
        if isinstance(data, dict):
            return data
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
        return {}

    def resolve_deputy(self, record, evidence):
        deputy_id = record["deputado_id"]
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                issuer="Câmara dos Deputados",
                value=deputy_id,
                entity__entity_type=Entity.Type.PERSON,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            person = matches[0].entity
            if person.name != record["nome"]:
                person.name = record["nome"]
                person.save(update_fields=["name", "updated_at"])
        else:
            person = Entity.objects.create(
                entity_type=Entity.Type.PERSON,
                name=record["nome"],
                description="Parlamentar identificado pelo cadastro oficial da Câmara dos Deputados.",
            )
            EntityIdentifier.objects.create(
                entity=person,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=deputy_id,
                issuer="Câmara dos Deputados",
                source_evidence=evidence,
            )
        person.source_evidence.add(evidence)
        return person

    @staticmethod
    def ensure_chamber_identifier(chamber, evidence):
        identifier, _ = EntityIdentifier.objects.get_or_create(
            entity=chamber,
            identifier_type=EntityIdentifier.Type.OFFICIAL,
            value="CAMARA-DOS-DEPUTADOS",
            issuer="Câmara dos Deputados",
            defaults={"source_evidence": evidence},
        )
        chamber.source_evidence.add(evidence)
        return identifier

    def create_mandate(self, person, chamber, record, evidence):
        role_name = f"Deputado Federal — {record['partido'] or 'partido não informado'}/{record['uf'] or 'UF não informada'}"
        role, _ = PublicRole.objects.get_or_create(
            person=person,
            organization=chamber,
            role_name=role_name,
            category=PublicRole.Category.ELECTED_MANDATE,
            valid_from=None,
            valid_to=None,
            defaults={
                "appointment_type": f"Legislatura {record['legislatura']}",
                "status": PublicRole.Status.DOCUMENTED,
                "primary_evidence": evidence,
                "metadata": {
                    "legislatura": record["legislatura"],
                    "inicio_legislatura": record["legislatura_inicio"],
                    "fim_legislatura": record["legislatura_fim"],
                    "periodo_individual": record["periodo_individual"],
                    "partido": record["partido"],
                    "uf": record["uf"],
                },
            },
        )
        role.evidence.add(evidence)
        relation, _ = Relationship.objects.get_or_create(
            source_entity=person,
            target_entity=chamber,
            relationship_type="mandato_documentado_em",
            valid_from=None,
            defaults={
                "description": (
                    f"Mandato eletivo documentado na Câmara dos Deputados, legislatura {record['legislatura']}; "
                    "as datas individuais de exercício não foram inferidas."
                ),
                "status": Relationship.Status.OBSERVED,
            },
        )
        relation.evidence.add(evidence)

    def parse_expense(self, row, deputy, year):
        supplier_name = str(row.get("nomeFornecedor") or "").strip()
        document = str(row.get("cnpjCpfFornecedor") or "").strip()
        if not supplier_name:
            return None
        cnpj = self.normalize_cnpj(document)
        return {
            "deputado_id": deputy["deputado_id"],
            "deputado_nome": deputy["nome"],
            "partido": deputy["partido"],
            "uf": deputy["uf"],
            "ano": year,
            "mes": row.get("mes"),
            "tipo_despesa": str(row.get("tipoDespesa") or "")[:240],
            "fornecedor_nome": supplier_name[:300],
            "fornecedor_tipo": "PJ" if cnpj else ("PF" if document else "NAO_IDENTIFICADO"),
            "fornecedor_cnpj": cnpj,
            "valor": self.normalize_amount(row.get("valorDocumento")),
            "data_documento": self.normalize_date(row.get("dataDocumento")),
            "documento_id": str(row.get("codDocumento") or ""),
            "documento_numero": str(row.get("numDocumento") or "")[:120],
            "tipo_documento": str(row.get("tipoDocumento") or "")[:120],
            "url_documento": str(row.get("urlDocumento") or "")[:1000],
            "parcela": str(row.get("parcela") or ""),
        }

    def link_expense(self, deputy, parsed, evidence):
        supplier = self.resolve_supplier(parsed, evidence)
        if supplier is None:
            return
        expense_date = None
        if parsed["data_documento"]:
            expense_date = datetime.strptime(parsed["data_documento"], "%Y-%m-%d").date()
        relation, _ = Relationship.objects.get_or_create(
            source_entity=deputy,
            target_entity=supplier,
            relationship_type="despesa_parlamentar_com",
            valid_from=expense_date,
            defaults={
                "description": (
                    f"Cota parlamentar: {parsed['tipo_despesa'] or 'tipo não informado'}; "
                    f"valor declarado: R$ {parsed['valor'] or 'não informado'}; "
                    f"documento: {parsed['documento_numero'] or parsed['documento_id'] or 'não informado'}."
                ),
                "status": Relationship.Status.OBSERVED,
            },
        )
        relation.evidence.add(evidence)

    def resolve_supplier(self, parsed, evidence):
        cnpj = parsed["fornecedor_cnpj"]
        if cnpj:
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.CNPJ,
                    value=cnpj,
                    entity__entity_type=Entity.Type.COMPANY,
                ).select_related("entity")[:2]
            )
            if len(matches) > 1:
                return None
            if matches:
                supplier = matches[0].entity
            else:
                supplier = Entity.objects.create(
                    entity_type=Entity.Type.COMPANY,
                    name=parsed["fornecedor_nome"],
                    description="Pessoa jurídica identificada como fornecedora em despesa da cota parlamentar.",
                )
                EntityIdentifier.objects.create(
                    entity=supplier,
                    identifier_type=EntityIdentifier.Type.CNPJ,
                    value=cnpj,
                    issuer="Câmara dos Deputados — Cota Parlamentar",
                    source_evidence=evidence,
                )
        else:
            entity_type = Entity.Type.PERSON if parsed["fornecedor_tipo"] == "PF" else Entity.Type.OTHER
            description = (
                "Pessoa física listada como fornecedora em despesa parlamentar; CPF descartado e identidade não consolidada por nome."
                if entity_type == Entity.Type.PERSON
                else "Fornecedor em despesa parlamentar sem CNPJ público validado."
            )
            supplier = Entity.objects.filter(
                entity_type=entity_type,
                name=parsed["fornecedor_nome"],
                description=description,
                source_evidence=evidence,
            ).first()
            if supplier is None:
                supplier = Entity.objects.create(
                    entity_type=entity_type,
                    name=parsed["fornecedor_nome"],
                    description=description,
                )
        supplier.source_evidence.add(evidence)
        return supplier

    def parse_proposition(self, row, deputy):
        proposition_id = str(row.get("id") or "").strip()
        if not proposition_id:
            return None
        sigla = str(row.get("siglaTipo") or "").strip()
        number = str(row.get("numero") or "").strip()
        year = str(row.get("ano") or "").strip()
        return {
            "proposicao_id": proposition_id,
            "deputado_id": deputy["deputado_id"],
            "deputado_nome": deputy["nome"],
            "tipo": sigla,
            "numero": number,
            "ano": year,
            "ementa": str(row.get("ementa") or "")[:2000],
            "data_apresentacao": self.normalize_date(row.get("dataApresentacao")),
            "uri": str(row.get("uri") or "")[:1000],
            "url_inteiro_teor": str(row.get("urlInteiroTeor") or "")[:1000],
        }

    def link_proposition(self, deputy, parsed, evidence):
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                issuer="Câmara dos Deputados — Proposição",
                value=parsed["proposicao_id"],
                entity__entity_type=Entity.Type.OTHER,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return
        if matches:
            proposition = matches[0].entity
        else:
            name = f"{parsed['tipo']} {parsed['numero']}/{parsed['ano']}".strip()
            proposition = Entity.objects.create(
                entity_type=Entity.Type.OTHER,
                name=name or f"Proposição Câmara {parsed['proposicao_id']}",
                description=parsed["ementa"],
            )
            EntityIdentifier.objects.create(
                entity=proposition,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=parsed["proposicao_id"],
                issuer="Câmara dos Deputados — Proposição",
                source_evidence=evidence,
            )
        proposition.source_evidence.add(evidence)
        relation, _ = Relationship.objects.get_or_create(
            source_entity=deputy,
            target_entity=proposition,
            relationship_type="apresentou_proposicao",
            valid_from=(
                datetime.strptime(parsed["data_apresentacao"], "%Y-%m-%d").date()
                if parsed["data_apresentacao"] else None
            ),
            defaults={
                "description": (
                    f"Autoria registrada na API da Câmara: {parsed['tipo']} "
                    f"{parsed['numero']}/{parsed['ano']}."
                ),
                "status": Relationship.Status.OBSERVED,
            },
        )
        relation.evidence.add(evidence)

    def save_evidence(self, source, run, record, source_url, external_id, connector):
        canonical = canonical_json_bytes(record)
        digest = hashlib.sha256(canonical).hexdigest()
        with transaction.atomic():
            evidence, created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": external_id[:240],
                    "source_url": source_url,
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {
                        "record": record,
                        "connector": connector,
                        "connector_version": CONNECTOR_VERSION,
                        "hash_scope": "JSON canônico dos campos públicos minimizados selecionados pelo NEXO.",
                        "redactions": [
                            "CPF de fornecedores não armazenado.",
                            "E-mail, telefone, endereço e dados pessoais não necessários não armazenados.",
                        ],
                    },
                },
            )
            archive_evidence_payload(evidence, canonical)
        return evidence, created

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def normalize_amount(value):
        value = str(value or "").strip()
        if not value:
            return ""
        normalized = value.replace(".", "").replace(",", ".") if "," in value else value
        try:
            amount = Decimal(normalized)
        except InvalidOperation:
            return ""
        if not amount.is_finite():
            return ""
        return format(amount.quantize(Decimal("0.01")), "f")

    @staticmethod
    def parse_date(value):
        value = str(value or "").strip()
        if not value:
            return None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(value[:19], fmt).date()
            except ValueError:
                continue
        return None

    @classmethod
    def normalize_date(cls, value):
        parsed = cls.parse_date(value)
        return parsed.isoformat() if parsed else ""
