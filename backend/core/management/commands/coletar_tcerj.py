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
from core.source_activation import mark_source_success
from core.models import Evidence, IngestionRun, Source


BASE_URL = "https://dados.tcerj.tc.br/api/v1"
SOURCE_NAME = "TCE-RJ — API de Dados Abertos"
CONNECTOR_VERSION = "1.0.0"
LICENSE = "Open Database License (ODbL)"

ENDPOINTS = {
    "prestacao_contas_estado": {"description": "Prestação de contas estadual.", "scope": "state", "params": ("csv", "jsonfull")},
    "compras_diretas_estado": {"description": "Compras diretas do Estado (SIGA).", "scope": "state", "params": ("inicio", "limite", "csv", "jsonfull")},
    "compras_covid_estado": {"description": "Compras estaduais relacionadas à COVID-19.", "scope": "state", "params": ("inicio", "limite", "csv", "jsonfull")},
    "contratos_estado": {"description": "Contratos estaduais publicados no SIGA.", "scope": "state", "params": ("inicio", "limite", "csv", "jsonfull")},
    "convenios_estado": {"description": "Convênios estaduais.", "scope": "state", "params": ("csv", "jsonfull")},
    "obras_paralisadas_estado": {"description": "Obras paralisadas estaduais.", "scope": "state", "params": ("inicio", "limite", "csv", "jsonfull")},
    "situacao_funcional_estado": {"description": "Situação funcional estadual.", "scope": "state", "params": ("inicio", "limite", "csv", "jsonfull")},
    "receitas_estado": {"description": "Receitas orçamentárias estaduais.", "scope": "state", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
    "empenho_estado": {"description": "Empenhos estaduais.", "scope": "state", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
    "dotacao_estado": {"description": "Dotações estaduais.", "scope": "state", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
    "contrato_estadual": {"description": "Contratos estaduais publicados no SIGFIS.", "scope": "state", "params": ("ano", "tp_contrato", "inicio", "limite", "csv", "jsonfull")},
    "prestacao_contas_municipio": {"description": "Prestação de contas municipais.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "compras_diretas_municipio": {"description": "Compras diretas municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "tipo_fornecedor", "csv", "jsonfull")},
    "compras_covid_municipio": {"description": "Compras municipais relacionadas à COVID-19.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "concessoes_publicas": {"description": "Concessões e parcerias público-privadas.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "contratos_municipio": {"description": "Contratos municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "convenios_municipio": {"description": "Convênios municipais.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "licitacoes": {"description": "Procedimentos licitatórios municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "situacao_funcional": {"description": "Situação funcional municipal.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "obras_paralisadas": {"description": "Obras paralisadas municipais.", "scope": "municipal", "params": ("ano", "csv", "jsonfull")},
    "gastos_com_pessoal": {"description": "Gastos municipais com pessoal.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "despesas_educacao": {"description": "Despesas municipais com educação.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "indicadores_educacao": {"description": "Indicadores municipais de educação.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "despesas_saude": {"description": "Despesas municipais com saúde.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "indicadores_saude": {"description": "Indicadores municipais de saúde.", "scope": "municipal", "params": ("csv", "jsonfull")},
    "receitas_municipio": {"description": "Receitas orçamentárias municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "receita_despesa": {"description": "Receitas e despesas municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "dotacao_municipio": {"description": "Dotações orçamentárias municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "empenho_municipio": {"description": "Empenhos municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "licitante_perdedor_municipio": {"description": "Licitantes perdedores em procedimentos municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "licitante_vencedor_municipio": {"description": "Licitantes vencedores em procedimentos municipais.", "scope": "municipal", "params": ("ano", "municipio", "inicio", "limite", "csv", "jsonfull")},
    "penalidades_ressarcimento_municipio": {"description": "Débitos e multas de jurisdicionados municipais.", "scope": "transparency", "params": ("tipo", "csv", "jsonfull")},
    "penalidades_ressarcimento_estado": {"description": "Débitos e multas de jurisdicionados estaduais.", "scope": "transparency", "params": ("tipo", "csv", "jsonfull")},
    "pagamento_convenio_tce": {"description": "Pagamentos de convênios divulgados pelo TCE-RJ.", "scope": "transparency", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
    "despesa_total_tce": {"description": "Despesas totais divulgadas pelo TCE-RJ.", "scope": "transparency", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
    "diaria_complementar_tce": {"description": "Diárias complementares divulgadas pelo TCE-RJ.", "scope": "transparency", "params": ("inicio", "limite", "csv", "jsonfull")},
    "terceirizados_tce": {"description": "Terceirizados divulgados pelo TCE-RJ.", "scope": "transparency", "params": ("inicio", "limite", "csv", "jsonfull")},
    "cargos_efetivos_tce": {"description": "Cargos efetivos divulgados pelo TCE-RJ.", "scope": "transparency", "params": ("inicio", "limite", "csv", "jsonfull")},
    "estagiarios_tce": {"description": "Estagiários divulgados pelo TCE-RJ.", "scope": "transparency", "params": ("inicio", "limite", "csv", "jsonfull")},
    "duodecimo_tce": {"description": "Duodécimos divulgados pelo TCE-RJ.", "scope": "transparency", "params": ("ano", "inicio", "limite", "csv", "jsonfull")},
}

RECORD_KEYS = ("data", "items", "results", "registros", "rows", "records", "result", "dados", "contratos", "licitacoes", "lista", "content", "retorno")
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
        parser.add_argument("--tipo")
        parser.add_argument("--tipo-fornecedor", dest="tipo_fornecedor")
        parser.add_argument("--jsonfull", action="store_true")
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
        effective_pages = max_pages if self.supports_pagination(config) else 1
        try:
            for page in range(effective_pages):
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
                if not self.supports_pagination(config) or len(records) < page_size:
                    break
                if pause:
                    time.sleep(pause)

            run.records_seen = seen
            run.records_created = created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            mark_source_success(source, seen)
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
    def supports_pagination(config):
        return "inicio" in config["params"] and "limite" in config["params"]

    @staticmethod
    def build_url(endpoint, config, options, offset, page_size):
        params = {}
        for key in config["params"]:
            if key == "inicio":
                value = offset
            elif key == "limite":
                value = page_size
            elif key == "csv":
                value = "false"
            elif key == "jsonfull":
                value = "true" if options.get("jsonfull") else "false"
            else:
                value = options.get(key)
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
        raw = b""
        for attempt in range(1, 5):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read()
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < 4:
                    time.sleep(5 * attempt)
                    continue
                raise CommandError(f"TCE-RJ respondeu HTTP {exc.code} para {url}.") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < 4:
                    time.sleep(5 * attempt)
                    continue
                raise CommandError(f"Falha de conexão com a API do TCE-RJ após 4 tentativas: {exc}") from exc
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
                "tipo": options.get("tipo"),
                "tipo_fornecedor": options.get("tipo_fornecedor"),
                "jsonfull": options.get("jsonfull", False),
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
