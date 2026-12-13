import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, PublicRole, Source


SOURCE_NAME = "Portal da Transparência — Pessoas Expostas Politicamente (PEPs)"
SOURCE_URL = "https://api.portaldatransparencia.gov.br/api-de-dados/peps"
CONNECTOR_VERSION = "1.1.0"
PUBLIC_FIELDS = (
    "id",
    "nome",
    "sigla_funcao",
    "descricao_funcao",
    "nivel_funcao",
    "cod_orgao",
    "nome_orgao",
    "dt_inicio_exercicio",
    "dt_fim_exercicio",
    "dt_fim_carencia",
)


class Command(BaseCommand):
    help = "Coleta registros públicos de PEPs da API do Portal da Transparência."

    def add_arguments(self, parser):
        parser.add_argument("--descricao-funcao")
        parser.add_argument("--todos", action="store_true",
                            help="Consulta todos os registros sem filtro de função.")
        parser.add_argument("--pagina-inicial", type=int, default=1)
        parser.add_argument("--max-paginas", type=int, default=0,
                            help="Máximo de páginas; zero percorre até a API retornar vazio.")
        parser.add_argument("--limite-registros", type=int, default=0,
                            help="Máximo de registros; zero não impõe limite.")
        parser.add_argument("--pausa", type=float, default=0.3)
        parser.add_argument("--timeout", type=int, default=30)

    def handle(self, *args, **options):
        api_key = getattr(settings, "PORTAL_TRANSPARENCIA_API_KEY", "")
        if not api_key:
            raise CommandError("Configure PORTAL_TRANSPARENCIA_API_KEY em backend/.env.")
        start = options["pagina_inicial"]
        pages = options["max_paginas"]
        limit = options["limite_registros"]
        timeout = options["timeout"]
        pause = options["pausa"]
        description = (options["descricao_funcao"] or "").strip()
        if bool(description) == bool(options["todos"]):
            raise CommandError("Informe --descricao-funcao TEXTO ou --todos.")
        if start < 1 or pages < 0 or limit < 0:
            raise CommandError("Página inicial deve ser >= 1; limites não podem ser negativos.")
        if not 0 <= pause <= 30 or not 5 <= timeout <= 120:
            raise CommandError("Use pausa entre 0 e 30 segundos e timeout entre 5 e 120.")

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
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )
        seen = created = page_count = 0
        query_context = {
            "descricaoFuncao": description or None,
            "consulta_completa": bool(options["todos"]),
        }
        try:
            page = start
            while True:
                if pages and page_count >= pages:
                    break
                records = self.fetch_page(api_key, description, page, timeout, pause)
                if not isinstance(records, list):
                    raise CommandError("Resposta inesperada da CGU: era esperada uma lista JSON.")
                if not records:
                    break
                page_count += 1
                for record in records:
                    seen += 1
                    sanitized = self.select_public_fields(record)
                    raw = json.dumps(
                        sanitized, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                    ).encode("utf-8")
                    digest = hashlib.sha256(raw).hexdigest()
                    external_id = str(sanitized.get("id") or digest)
                    with transaction.atomic():
                        evidence, was_created = Evidence.objects.get_or_create(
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
                                    "record": sanitized,
                                    "query": {**query_context, "pagina": page},
                                    "connector_version": CONNECTOR_VERSION,
                                    "hash_algorithm": "SHA-256",
                                    "hash_scope": "JSON canônico dos campos públicos selecionados; CPF excluído.",
                                    "privacy_note": "CPF não é armazenado; não tentar reidentificação.",
                                },
                            },
                        )
                        archive_evidence_payload(evidence, raw)
                        self.save_public_role(evidence, sanitized)
                    created += int(was_created)
                    if limit and seen >= limit:
                        break
                self.stdout.write(f"Página {page}: {len(records)} recebidos.")
                if limit and seen >= limit:
                    break
                page += 1

            run.records_seen = seen
            run.records_created = created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "records_seen", "records_created", "status", "finished_at",
            ])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"Coleta PEP concluída. Páginas: {page_count}; recebidos: {seen}; "
                f"evidências novas: {created}."
            ))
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

    @staticmethod
    def select_public_fields(record):
        if not isinstance(record, dict):
            return {}
        return {
            field: str(record.get(field) or "").strip()
            for field in PUBLIC_FIELDS
            if record.get(field) is not None
        }

    def fetch_page(self, api_key, description, page, timeout, pause):
        params = {"pagina": page}
        if description:
            params["descricaoFuncao"] = description
        query = urllib.parse.urlencode(params)
        request = urllib.request.Request(
            f"{SOURCE_URL}?{query}",
            headers={
                "Accept": "application/json",
                "chave-api-dados": api_key,
                "User-Agent": "NEXO/1.0",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
            if pause:
                time.sleep(pause)
            return json.loads(raw.decode("utf-8-sig")) if raw else []
        except urllib.error.HTTPError as exc:
            if pause:
                time.sleep(pause)
            if exc.code == 204:
                return []
            if exc.code in (401, 403):
                raise CommandError("CGU recusou a chave PORTAL_TRANSPARENCIA_API_KEY.") from exc
            if exc.code == 429:
                raise CommandError(
                    "CGU limitou a taxa de requisições (HTTP 429); aguarde antes de tentar novamente."
                ) from exc
            detail = exc.read().decode("utf-8", errors="replace").strip()[:500]
            message = f"CGU respondeu HTTP {exc.code}"
            if detail:
                message += f": {detail}"
            raise CommandError(message) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CommandError(f"Falha de conexão com a CGU: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError("A CGU retornou conteúdo que não é JSON UTF-8 válido.") from exc


    def save_public_role(self, evidence, record):
        pep_id = str(record.get("id") or "").strip()
        person_name = str(record.get("nome") or "").strip()
        if not pep_id or not person_name:
            return

        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.OFFICIAL,
            value=pep_id,
            issuer="CGU — Identificador PEP",
            entity__entity_type=Entity.Type.PERSON,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            raise CommandError(f"Identificador PEP duplicado no banco: {pep_id}.")
        if matches:
            person = matches[0].entity
        else:
            person = Entity.objects.create(
                entity_type=Entity.Type.PERSON,
                name=person_name,
                description="Pessoa identificada na base pública de Pessoas Expostas Politicamente da CGU.",
            )
            EntityIdentifier.objects.create(
                entity=person,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=pep_id,
                issuer="CGU — Identificador PEP",
                source_evidence=evidence,
            )
        person.source_evidence.add(evidence)

        organization = None
        organization_code = str(record.get("cod_orgao") or "").strip()
        organization_name = str(record.get("nome_orgao") or "").strip()
        if organization_code and organization_name:
            org_matches = list(EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=organization_code,
                issuer="CGU — Código de órgão",
                entity__entity_type=Entity.Type.PUBLIC_BODY,
            ).select_related("entity")[:2])
            if len(org_matches) > 1:
                raise CommandError(f"Código de órgão CGU duplicado: {organization_code}.")
            if org_matches:
                organization = org_matches[0].entity
            else:
                organization = Entity.objects.create(
                    entity_type=Entity.Type.PUBLIC_BODY,
                    name=organization_name,
                    description="Órgão informado no registro público de PEP da CGU.",
                )
                EntityIdentifier.objects.create(
                    entity=organization,
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=organization_code,
                    issuer="CGU — Código de órgão",
                    source_evidence=evidence,
                )
            organization.source_evidence.add(evidence)

        function_name = str(record.get("descricao_funcao") or "").strip()
        role_name = f"Classificação PEP — {function_name}" if function_name else "Classificação PEP"
        valid_from = self.parse_public_date(record.get("dt_inicio_exercicio"))
        valid_to = self.parse_public_date(record.get("dt_fim_exercicio"))
        role, _ = PublicRole.objects.get_or_create(
            person=person,
            organization=organization,
            role_name=role_name,
            category=PublicRole.Category.PEP_CLASSIFICATION,
            valid_from=valid_from,
            valid_to=valid_to,
            defaults={
                "primary_evidence": evidence,
                "appointment_type": str(record.get("nivel_funcao") or ""),
                "metadata": {
                    "sigla_funcao": str(record.get("sigla_funcao") or ""),
                    "dt_fim_carencia": str(record.get("dt_fim_carencia") or ""),
                    "source_record_id": pep_id,
                    "interpretation": "Classificação PEP; não equivale, isoladamente, a prova de exercício atual de cargo.",
                },
            },
        )
        role.evidence.add(evidence)

    @staticmethod
    def parse_public_date(value):
        if not value:
            return None
        for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(value).strip(), pattern).date()
            except ValueError:
                continue
        return None
