import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import (
    Entity,
    EntityIdentifier,
    Evidence,
    IngestionRun,
    Relationship,
    Source,
)


BASE_URL = "https://api.portaldatransparencia.gov.br/api-de-dados"
SOURCE_CONFIG = {
    "ceis": {
        "name": "Portal da Transparência — CEIS",
        "endpoint": "/ceis",
        "relationship": "consta_no_ceis",
    },
    "cnep": {
        "name": "Portal da Transparência — CNEP",
        "endpoint": "/cnep",
        "relationship": "consta_no_cnep",
    },
    "ceaf": {
        "name": "Portal da Transparência — CEAF",
        "endpoint": "/ceaf",
        "relationship": "consta_no_ceaf",
    },
}
CONNECTOR_VERSION = "1.0.0"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")


class Command(BaseCommand):
    help = "Importa registros públicos dos cadastros CEIS e CNEP."

    def add_arguments(self, parser):
        parser.add_argument("--tipo", choices=["ceis", "cnep", "ceaf", "ambos", "todos"], default="todos")
        parser.add_argument("--max-paginas", type=int, default=0)
        parser.add_argument("--limite-registros", type=int, default=0)
        parser.add_argument("--pausa", type=float, default=0.3)
        parser.add_argument("--timeout", type=int, default=60)
        parser.add_argument("--data-inicial", default="", help="Data inicial da sanção/publicação (DD/MM/AAAA).")
        parser.add_argument("--data-final", default="", help="Data final da sanção/publicação (DD/MM/AAAA).")

    def handle(self, *args, **options):
        api_key = getattr(settings, "PORTAL_TRANSPARENCIA_API_KEY", "")
        if not api_key:
            raise CommandError(
                "Configure PORTAL_TRANSPARENCIA_API_KEY em backend/.env antes da coleta."
            )
        if options["max_paginas"] < 0 or options["limite_registros"] < 0:
            raise CommandError("Limites não podem ser negativos.")
        if not 0 <= options["pausa"] <= 30:
            raise CommandError("--pausa deve ficar entre 0 e 30 segundos.")
        if not 5 <= options["timeout"] <= 300:
            raise CommandError("--timeout deve ficar entre 5 e 300 segundos.")
        today = timezone.now().date()
        start_date = options.get("data_inicial") or (today - timedelta(days=365)).strftime("%d/%m/%Y")
        end_date = options.get("data_final") or today.strftime("%d/%m/%Y")
        try:
            parsed_start = datetime.strptime(start_date, "%d/%m/%Y").date()
            parsed_end = datetime.strptime(end_date, "%d/%m/%Y").date()
        except ValueError as exc:
            raise CommandError("Datas devem estar no formato DD/MM/AAAA.") from exc
        if parsed_start > parsed_end:
            raise CommandError("--data-inicial não pode ser posterior a --data-final.")
        options["data_inicial"] = start_date
        options["data_final"] = end_date

        types = (["ceis", "cnep"] if options["tipo"] == "ambos" else
                 ["ceis", "cnep", "ceaf"] if options["tipo"] == "todos" else
                 [options["tipo"]])
        totals = {"seen": 0, "created": 0}
        for registry_type in types:
            result = self.collect_registry(registry_type, api_key, options)
            totals["seen"] += result["seen"]
            totals["created"] += result["created"]
        self.stdout.write(self.style.SUCCESS(
            f"Sanções concluídas: registros consultados {totals['seen']}; "
            f"novas evidências {totals['created']}."
        ))

    def collect_registry(self, registry_type, api_key, options):
        config = SOURCE_CONFIG[registry_type]
        source, _ = Source.objects.get_or_create(
            name=config["name"],
            defaults={
                "publisher": "Controladoria-Geral da União",
                "description": (
                    "Cadastro público de sanções administrativas aplicadas a pessoas físicas "
                    "ou jurídicas, conforme registros publicados pelo Portal da Transparência."
                ),
                "base_url": f"{BASE_URL}{config['endpoint']}",
                "access_method": "rest_api",
                "expected_frequency": "Conforme atualização do Portal da Transparência.",
                "status": Source.Status.ACTIVE,
            },
        )
        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        try:
            page = 1
            while True:
                date_filters = (
                    {"dataPublicacaoInicio": options["data_inicial"], "dataPublicacaoFim": options["data_final"]}
                    if registry_type == "ceaf"
                    else {"dataInicialSancao": options["data_inicial"], "dataFinalSancao": options["data_final"]}
                )
                payload = self.get_json(
                    config["endpoint"], {"pagina": page, **date_filters}, api_key,
                    options["timeout"], options["pausa"],
                )
                if not isinstance(payload, list):
                    raise CommandError(
                        f"Resposta inesperada no {registry_type.upper()}, página {page}."
                    )
                if not payload:
                    break
                for item in payload:
                    seen += 1
                    created += int(self.save_sanction(
                        source, run, registry_type, item,
                    ))
                    if options["limite_registros"] and seen >= options["limite_registros"]:
                        break
                if options["limite_registros"] and seen >= options["limite_registros"]:
                    break
                if options["max_paginas"] and page >= options["max_paginas"]:
                    break
                page += 1

            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "status", "records_seen", "records_created", "finished_at",
            ])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.records_seen = seen
            run.records_created = created
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta {registry_type.upper()}: {exc}") from exc
        return {"seen": seen, "created": created}

    @staticmethod
    def get_json(path, params, api_key, timeout, pause):
        url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "chave-api-dados": api_key,
                "User-Agent": "NEXO/1.0 (public-data research)",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
            if pause:
                time.sleep(pause)
            return json.loads(raw.decode("utf-8")) if raw else []
        except urllib.error.HTTPError as exc:
            if pause:
                time.sleep(pause)
            if exc.code == 204:
                return []
            if exc.code in (401, 403):
                raise CommandError("A API recusou a chave PORTAL_TRANSPARENCIA_API_KEY.") from exc
            if exc.code == 429:
                raise CommandError("Limite da API atingido (HTTP 429); aguarde antes de repetir.") from exc
            detail = exc.read().decode("utf-8", errors="replace").strip()[:500]
            message = f"Portal da Transparência respondeu HTTP {exc.code}"
            if detail:
                message += f": {detail}"
            raise CommandError(message) from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise CommandError(f"Falha de comunicação com o Portal da Transparência: {exc}") from exc

    def save_sanction(self, source, run, registry_type, item):
        if not isinstance(item, dict) or item.get("id") is None:
            return False
        person_data = item.get("pessoa") or {}
        sanctioned_data = item.get("sancionado") or {}
        cnpj = self.normalize_cnpj(person_data.get("cnpjFormatado"))
        if not cnpj:
            cnpj = self.normalize_cnpj(sanctioned_data.get("cnpj"))
        punishment = item.get("punicao") or {}
        person_name = (
            person_data.get("nome")
            or sanctioned_data.get("nome")
            or punishment.get("nomePunido")
            or item.get("nomeInformadoOrgaoResponsavel")
            or ""
        )
        person_type = str(person_data.get("tipo") or "").upper()
        is_ceaf = registry_type == "ceaf"
        is_company = bool(cnpj) or "JURID" in person_type or person_type == "PJ"
        public_record = {
            "id": str(item.get("id")),
            "data_referencia": item.get("dataReferencia") or "",
            "data_inicio_sancao": item.get("dataInicioSancao") or "",
            "data_fim_sancao": item.get("dataFimSancao") or "",
            "data_publicacao_sancao": item.get("dataPublicacaoSancao") or item.get("dataPublicacao") or "",
            "data_transitado_julgado": item.get("dataTransitadoJulgado") or "",
            "tipo_sancao": self.select_named_object(item.get("tipoSancao") or item.get("tipoPunicao")),
            "fonte_sancao": self.select_named_object(item.get("fonteSancao")),
            "fundamentacao": item.get("fundamentacao") or [],
            "orgao_sancionador": self.select_agency(item.get("orgaoSancionador") or item.get("orgaoLotacao")),
            "pessoa": {
                "id": str(person_data.get("id") or ""),
                "nome": str(person_name),
                "tipo": str(person_data.get("tipo") or ("FISICA" if is_ceaf else "")),
                "cnpj": cnpj,
            },
            "cargo_efetivo": item.get("cargoEfetivo") or "",
            "cargo_comissao": item.get("cargoComissao") or "",
            "codigo_cargo_comissao": item.get("codigoCargoComissao") or "",
            "punicao": {
                key: str(punishment.get(key) or "")
                for key in ("portaria", "processo", "paginaDOU", "secaoDOU")
                if punishment.get(key) is not None
            },
            "texto_publicacao": item.get("textoPublicacao") or "",
            "link_publicacao": item.get("linkPublicacao") or "",
            "detalhamento_publicacao": item.get("detalhamentoPublicacao") or "",
            "numero_processo": item.get("numeroProcesso") or punishment.get("processo") or "",
        }
        evidence_document = {
            "record": public_record,
            "source_context": {
                "registry": registry_type.upper(),
                "endpoint": f"{BASE_URL}{SOURCE_CONFIG[registry_type]['endpoint']}",
            },
            "hash_scope": (
                "JSON canônico de campos públicos selecionados; CPF e códigos pessoais "
                "não são armazenados."
            ),
        }
        canonical = json.dumps(
            evidence_document, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()

        with transaction.atomic():
            evidence, evidence_created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": f"{registry_type.upper()}:{item['id']}",
                    "source_url": f"{BASE_URL}{SOURCE_CONFIG[registry_type]['endpoint']}",
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {
                        **evidence_document,
                        "hash_algorithm": "SHA-256",
                    },
                },
            )
            archive_evidence_payload(evidence, canonical)
            subject = self.resolve_subject(
                person_name, cnpj, is_company, person_data.get("id"), evidence,
            )
            if subject is None:
                return evidence_created

            sanction_name = f"Registro {registry_type.upper()} #{item['id']}"
            sanction_entity, _ = Entity.objects.get_or_create(
                entity_type=Entity.Type.OTHER,
                name=sanction_name,
                defaults={
                    "description": (
                        f"Registro de sanção publicado no cadastro {registry_type.upper()}; "
                        "consulte a evidência oficial para situação, vigência e fundamentação."
                    ),
                },
            )
            record_identifier = f"{registry_type.upper()}:{item['id']}"
            identifier_matches = list(
                EntityIdentifier.objects.filter(
                    entity=sanction_entity,
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=record_identifier,
                    issuer="Portal da Transparência — Registro de Sanção",
                )[:1]
            )
            if not identifier_matches:
                EntityIdentifier.objects.create(
                    entity=sanction_entity,
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=record_identifier,
                    issuer="Portal da Transparência — Registro de Sanção",
                    source_evidence=evidence,
                )

            relationship, _ = Relationship.objects.get_or_create(
                source_entity=subject,
                target_entity=sanction_entity,
                relationship_type=SOURCE_CONFIG[registry_type]["relationship"],
                valid_from=self.parse_date(public_record["data_inicio_sancao"]) if not is_ceaf else None,
                valid_to=self.parse_date(public_record["data_fim_sancao"]) if not is_ceaf else None,
                defaults={
                    "description": (
                        f"Registro {registry_type.upper()} nº {item['id']}; "
                        f"tipo de sanção: {public_record['tipo_sancao'].get('descricao') or public_record['tipo_sancao'].get('descricaoResumida') or 'não informado'}; "
                        f"órgão: {public_record['orgao_sancionador'].get('nome') or 'não informado'}; "
                        f"cargo efetivo: {public_record['cargo_efetivo'] or 'não informado'}; "
                        f"cargo em comissão: {public_record['cargo_comissao'] or 'não informado'}."
                    ),
                    "status": Relationship.Status.OBSERVED,
                },
            )
            relationship.evidence.add(evidence)
        return evidence_created

    def resolve_subject(self, name, cnpj, is_company, portal_person_id, evidence):
        if not name:
            return None
        entity_type = Entity.Type.COMPANY if is_company else Entity.Type.PERSON
        if not cnpj and not portal_person_id:
            return None
        if cnpj:
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.CNPJ,
                    value=cnpj,
                    entity__entity_type=Entity.Type.COMPANY,
                ).select_related("entity")[:2]
            )
            issuer = "Receita Federal"
            identifier_type = EntityIdentifier.Type.CNPJ
            identifier_value = cnpj
        elif portal_person_id:
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=str(portal_person_id),
                    issuer="Portal da Transparência — Pessoa ID",
                    entity__entity_type=entity_type,
                ).select_related("entity")[:2]
            )
            issuer = "Portal da Transparência — Pessoa ID"
            identifier_type = EntityIdentifier.Type.OFFICIAL
            identifier_value = str(portal_person_id)
        else:
            matches = []
            issuer = ""
            identifier_type = None
            identifier_value = ""
        if len(matches) > 1:
            return None
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=entity_type,
                name=str(name),
                description=(
                    "Pessoa/empresa identificada em registro público de sanção; "
                    "a identidade deve ser interpretada somente com base na evidência."
                ),
            )
            if identifier_type:
                EntityIdentifier.objects.create(
                    entity=entity,
                    identifier_type=identifier_type,
                    value=identifier_value,
                    issuer=issuer,
                    source_evidence=evidence,
                )
        entity.source_evidence.add(evidence)
        return entity

    @staticmethod
    def select_named_object(value):
        if not isinstance(value, dict):
            return {}
        return {
            key: str(value.get(key) or "")
            for key in ("descricao", "descricaoResumida", "descricaoPortal", "nomeExibicao")
            if value.get(key) is not None
        }

    @staticmethod
    def select_agency(value):
        if not isinstance(value, dict):
            return {}
        return {
            key: str(value.get(key) or "")
            for key in ("nome", "sigla", "siglaDaPasta", "siglaUf", "poder", "esfera")
            if value.get(key) is not None
        }

    @staticmethod
    def normalize_cnpj(value):
        if not value:
            return ""
        normalized = re.sub(r"[^A-Z0-9]", "", str(value).upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def parse_date(value):
        if not value:
            return None
        for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(value), pattern).date()
            except ValueError:
                continue
        return None
