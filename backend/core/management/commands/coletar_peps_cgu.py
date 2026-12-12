import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Evidence, IngestionRun, Source


SOURCE_NAME = "Portal da Transparência — Pessoas Expostas Politicamente (PEPs)"
SOURCE_URL = "https://api.portaldatransparencia.gov.br/api-de-dados/peps"
CONNECTOR_VERSION = "1.0.0"


class Command(BaseCommand):
    help = "Coleta registros públicos de PEPs da API do Portal da Transparência."

    def add_arguments(self, parser):
        parser.add_argument("--descricao-funcao", required=True)
        parser.add_argument("--pagina-inicial", type=int, default=1)
        parser.add_argument("--max-paginas", type=int, default=1)
        parser.add_argument("--timeout", type=int, default=30)

    def handle(self, *args, **options):
        api_key = getattr(settings, "PORTAL_TRANSPARENCIA_API_KEY", "")
        if not api_key:
            raise CommandError("Configure PORTAL_TRANSPARENCIA_API_KEY em backend/.env.")
        start = options["pagina_inicial"]
        pages = options["max_paginas"]
        timeout = options["timeout"]
        if start < 1 or pages < 1 or pages > 20 or timeout < 5 or timeout > 120:
            raise CommandError("Use página inicial >= 1, máximo de 1 a 20 páginas e timeout entre 5 e 120.")
        description = options["descricao_funcao"].strip()
        if not description:
            raise CommandError("--descricao-funcao não pode ficar vazio.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Controladoria-Geral da União",
                "description": "Registros públicos de pessoas enquadradas como PEP na base consultada.",
                "base_url": "https://portaldatransparencia.gov.br/",
                "access_method": "api",
                "expected_frequency": "Sob demanda; sujeito aos limites publicados pela CGU",
                "status": Source.Status.ACTIVE,
            },
        )
        run = IngestionRun.objects.create(
            source=source, status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(), connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        try:
            for page in range(start, start + pages):
                records = self.fetch_page(api_key, description, page, timeout)
                if not isinstance(records, list):
                    raise CommandError("Resposta inesperada da CGU: era esperada uma lista JSON.")
                if not records:
                    break
                seen += len(records)
                for record in records:
                    raw = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
                    digest = hashlib.sha256(raw).hexdigest()
                    external_id = str(record.get("id") or digest)
                    with transaction.atomic():
                        _, was_created = Evidence.objects.get_or_create(
                            source=source,
                            sha256=digest,
                            defaults={
                                "ingestion_run": run,
                                "external_id": external_id,
                                "source_url": SOURCE_URL,
                                "collected_at": timezone.now(),
                                "mime_type": "application/json",
                                "byte_size": len(raw),
                                "metadata": {
                                    "record": record,
                                    "query": {"descricaoFuncao": description, "pagina": page},
                                    "connector_version": CONNECTOR_VERSION,
                                    "hash_algorithm": "SHA-256",
                                    "hash_scope": "JSON canônico do registro retornado pela API.",
                                    "privacy_note": "Identificadores pessoais mascarados pela fonte são preservados como publicados; não tentar reidentificação.",
                                },
                            },
                        )
                    created += int(was_created)
                self.stdout.write(f"Página {page}: {len(records)} recebidos.")
            run.records_seen = seen
            run.records_created = created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(f"Coleta PEP concluída. Recebidos: {seen}; evidências novas: {created}."))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.records_seen = seen
            run.records_created = created
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta PEPs CGU: {exc}") from exc

    def fetch_page(self, api_key, description, page, timeout):
        query = urllib.parse.urlencode({"descricaoFuncao": description, "pagina": page})
        request = urllib.request.Request(
            f"{SOURCE_URL}?{query}",
            headers={"Accept": "application/json", "chave-api-dados": api_key, "User-Agent": "NEXO/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8-sig"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise CommandError("CGU limitou a taxa de requisições (HTTP 429); aguarde antes de tentar novamente.") from exc
            raise CommandError(f"CGU respondeu HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CommandError(f"Falha de conexão com a CGU: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError("A CGU retornou conteúdo que não é JSON UTF-8 válido.") from exc
