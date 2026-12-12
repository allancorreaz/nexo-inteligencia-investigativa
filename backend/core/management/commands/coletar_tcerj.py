import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload, canonical_json_bytes
from core.models import Evidence, IngestionRun, Source


BASE_URL = "https://dados.tcerj.tc.br/api/v1"
SOURCE_NAME = "TCE-RJ — API de Dados Abertos"
CONNECTOR_VERSION = "1.0.0"
LICENSE = "Open Database License (ODbL)"

ENDPOINTS = {
    "contratos_municipio": {
        "description": "Contratos dos municípios jurisdicionados ao TCE-RJ.",
        "scope": "municipal",
        "params": ("ano", "municipio", "inicio", "limite"),
    },
    "licitacoes": {
        "description": "Procedimentos licitatórios dos municípios jurisdicionados ao TCE-RJ.",
        "scope": "municipal",
        "params": ("ano", "municipio", "inicio", "limite"),
    },
    "licitante_vencedor_municipio": {
        "description": "Licitantes vencedores publicados pelos municípios jurisdicionados.",
        "scope": "municipal",
        "params": ("ano", "municipio", "inicio", "limite"),
    },
    "situacao_funcional": {
        "description": "Dados de situação funcional informados pelos municípios jurisdicionados.",
        "scope": "municipal",
        "params": ("ano", "municipio", "inicio", "limite"),
    },
    "contrato_estadual": {
        "description": "Contratos do Estado do Rio de Janeiro publicados na API do TCE-RJ.",
        "scope": "state",
        "params": ("ano", "tp_contrato", "inicio", "limite"),
    },
    "terceirizados_tce": {
        "description": "Dados públicos de terceirizados disponibilizados pelo TCE-RJ.",
        "scope": "state",
        "params": ("inicio", "limite"),
    },
    "cargos_efetivos_tce": {
        "description": "Dados públicos de cargos efetivos disponibilizados pelo TCE-RJ.",
        "scope": "state",
        "params": ("inicio", "limite"),
    },
}

RECORD_KEYS = ("data", "items", "results", "registros", "rows", "records", "result", "dados")
IDENTIFIER_KEYS = (
    "id", "codigo", "numero", "numeroContrato", "numero_contrato",
    "numero_processo", "processo", "idContrato", "id_licitacao",
)


class Command(BaseCommand):
    help = "Coleta dados oficiais de contratos, licitações e vínculos publicados pelo TCE-RJ."

    def add_arguments(self, parser):
        parser.add_argument("--endpoint", choices=tuple(ENDPOINTS), required=True)
        parser.add_argument("--ano", type=int)
        parser.add_argument("--municipio")
        parser.add_argument("--tp-contrato", dest="tp_contrato")
        parser.add_argument("--inicio", type=int, default=0)
        parser.add_argument("--limite-pagina", type=int, default=500)
        parser.add_argument("--max-paginas", type=int, default=1)
        parser.add_argument("--timeout", type=int, default=45)
        parser.add_argument("--pausa", type=float, default=0.25)

    def handle(self, *args, **options):
        endpoint = options["endpoint"]
        config = ENDPOINTS[endpoint]
        start = options["inicio"]
        page_size = options["limite_pagina"]
        max_pages = options["max_paginas"]
        timeout = options["timeout"]
        pause = options["pausa"]

        if start < 0:
            raise CommandError("--inicio não pode ser negativo.")
        if not 1 <= page_size <= 1000:
            raise CommandError("--limite-pagina deve ficar entre 1 e 1000.")
        if not 1 <= max_pages <= 100:
            raise CommandError("--max-paginas deve ficar entre 1 e 100.")
        if not 5 <= timeout <= 180:
            raise CommandError("--timeout deve ficar entre 5 e 180 segundos.")
        if not 0 <= pause <= 10:
            raise CommandError("--pausa deve ficar entre 0 e 10 segundos.")
        if config["scope"] == "municipal" and options.get("municipio"):
            options["municipio"] = options["municipio"].strip()
            if len(options["municipio"]) > 120:
                raise CommandError("--municipio deve ter no máximo 120 caracteres.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Tribunal de Contas do Estado do Rio de Janeiro",
                "description": (
                    "Dados abertos de contratos, licitações, situação funcional e transparência "
                    "dos órgãos e municípios jurisdicionados ao TCE-RJ. A completude e consistência "
                    "dos registros dependem das unidades que os informam."
                ),
                "base_url": BASE_URL,
                "access_method": "api",
                "expected_frequency": "Conforme atualização dos jurisdicionados e do TCE-RJ.",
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
            for page in range(max_pages):
                offset = start + page * page_size
                url = self.build_url(endpoint, config, options, offset, page_size)
                payload = self.fetch_json(url, timeout)
                records = self.extract_records(payload)
                if not records:
                    break

                for row_index, record in enumerate(records):
                    seen += 1
                    created += int(self.save_evidence(
                        source=source,
                        run=run,
                        endpoint=endpoint,
                        record=record,
                        url=url,
                        offset=offset,
                        row_index=row_index,
                        options=options,
                    ))

                self.stdout.write(f"{endpoint}: deslocamento {offset}; {len(records)} registros.")
                if len(records) < page_size:
                    break
                if pause:
                    time.sleep(pause)

            run.records_seen = seen
            run.records_created = created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"TCE-RJ concluído: endpoint {endpoint}; registros recebidos {seen}; "
                f"novas evidências {created}."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta TCE-RJ: {exc}") from exc

    @staticmethod
    def build_url(endpoint, config, options, offset, page_size):
        params = {"inicio": offset, "limite": page_size, "csv": "false"}
        for key in config["params"]:
            value = options.get(key)
            if key == "limite":
                value = page_size
            elif key == "inicio":
                value = offset
            if value not in (None, ""):
                params[key] = value
        return f"{BASE_URL}/{endpoint}?{urllib.parse.urlencode(params)}"

    @staticmethod
    def fetch_json(url, timeout):
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "NEXO-Inteligencia-Investigativa/1.0 (+dados-abertos)",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise CommandError(f"TCE-RJ respondeu HTTP {exc.code} para {url}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CommandError(f"Falha de conexão com a API do TCE-RJ: {exc}") from exc
        try:
            return json.loads(raw.decode("utf-8-sig")) if raw else []
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError("TCE-RJ retornou conteúdo que não é JSON UTF-8 válido.") from exc

    @classmethod
    def extract_records(cls, payload):
        if payload is None or payload == [] or payload == {}:
            return []
        if isinstance(payload, list):
            if not all(isinstance(item, dict) for item in payload):
                raise CommandError("A lista retornada pelo TCE-RJ contém itens em formato inesperado.")
            return payload
        if isinstance(payload, dict):
            for key in RECORD_KEYS:
                if key in payload:
                    return cls.extract_records(payload[key])
            # Some endpoints return a single record rather than a paginated envelope.
            if any(key in payload for key in IDENTIFIER_KEYS):
                return [payload]
        raise CommandError(
            "Formato de resposta TCE-RJ não reconhecido. "
            "Verifique o schema publicado antes de adaptar o normalizador."
        )

    def save_evidence(self, source, run, endpoint, record, url, offset, row_index, options):
        canonical = canonical_json_bytes(record)
        digest = hashlib.sha256(canonical).hexdigest()
        external_id = self.external_identifier(record) or f"{endpoint}:{digest}"
        evidence_document = {
            "record": record,
            "connector": "TCE-RJ API de Dados Abertos",
            "connector_version": CONNECTOR_VERSION,
            "endpoint": endpoint,
            "query_context": {
                "ano": options.get("ano"),
                "municipio": options.get("municipio"),
                "tp_contrato": options.get("tp_contrato"),
                "inicio": offset,
                "row": row_index,
            },
            "license": LICENSE,
            "hash_algorithm": "SHA-256",
            "hash_scope": (
                "JSON canônico do registro retornado pela API TCE-RJ; "
                "não representa os bytes HTTP originais."
            ),
            "source_limitations": (
                "A completude e consistência dos dados são responsabilidade das unidades "
                "jurisdicionadas que os cadastram."
            ),
        }
        canonical_document = canonical_json_bytes(evidence_document)
        # The hash and archive refer to the complete evidence envelope, including query context.
        digest = hashlib.sha256(canonical_document).hexdigest()
        with transaction.atomic():
            evidence, was_created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": external_id,
                    "source_url": url,
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical_document),
                    "metadata": evidence_document,
                },
            )
        archive_evidence_payload(evidence, canonical_document)
        return was_created

    @staticmethod
    def external_identifier(record):
        for key in IDENTIFIER_KEYS:
            value = record.get(key)
            if value not in (None, ""):
                return str(value)[:240]
        return ""
