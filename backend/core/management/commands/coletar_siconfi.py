import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Source
from core.source_activation import mark_source_success

API_URL = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/entes"
SOURCE_NAME = "Tesouro Nacional — SICONFI (entes declarantes)"
CONNECTOR_VERSION = "1.0.0"


class Command(BaseCommand):
    help = "Coleta entes declarantes do SICONFI (Tesouro Nacional), sem chave, com filtro opcional por UF."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=45)
        parser.add_argument("--uf", default="", help="Filtrar por UF (ex.: RJ). Sem filtro, use --max-registros.")
        parser.add_argument("--max-registros", type=int, default=500)
        parser.add_argument("--max-paginas", type=int, default=5)

    def handle(self, *args, **options):
        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Secretaria do Tesouro Nacional",
                "description": "Entes federados declarantes do SICONFI (União, estados, DF e municípios), base para RREO/RGF/DCA.",
                "base_url": "https://apidatalake.tesouro.gov.br/ords/siconfi/tt",
                "access_method": "rest_api",
                "expected_frequency": "Conforme atualização do Tesouro; coleta mensal basta.",
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source, status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(), connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        try:
            for record in self.iter_records(options):
                if seen >= options["max_registros"]:
                    break
                seen += 1
                evidence, was_created = self.persist_evidence(source, run, record)
                created += int(was_created)
                self.resolve_entity(record, evidence)
            if seen == 0:
                raise CommandError("O SICONFI não retornou entes para os filtros informados.")
            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_seen", "records_created", "finished_at"])
            mark_source_success(source, seen)
            self.stdout.write(self.style.SUCCESS(
                f"SICONFI concluído: {seen} entes; {created} novas evidências."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.records_seen = seen
            run.records_created = created
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta do SICONFI: {exc}") from exc

    def iter_records(self, options):
        offset = 0
        for _ in range(max(1, options["max_paginas"])):
            params = {"offset": offset}
            payload = self.fetch_json(params, options["timeout"])
            items = payload.get("items") or []
            for item in items:
                record = self.parse_record(item)
                if record and (not options["uf"] or record["uf"] == options["uf"].upper()):
                    yield record
            if not payload.get("hasMore") or not items:
                break
            offset += len(items)

    def fetch_json(self, params, timeout):
        url = f"{API_URL}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url, headers={"Accept": "application/json", "User-Agent": "NEXO-Inteligencia-Investigativa/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError(f"Não foi possível acessar o SICONFI: {exc}") from exc

    @staticmethod
    def parse_record(item):
        code = str(item.get("cod_ibge") or "").strip()
        name = str(item.get("ente") or "").strip()
        if not code or not name:
            return None
        return {
            "cod_ibge": code, "nome": name,
            "uf": str(item.get("uf") or "").strip().upper(),
            "esfera": str(item.get("esfera") or "").strip(),
            "record": item,
        }

    def persist_evidence(self, source, run, record):
        payload = record["record"]
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        evidence, created = Evidence.objects.get_or_create(
            source=source, sha256=digest,
            defaults={
                "ingestion_run": run,
                "external_id": f"ENTE:{record['cod_ibge']}",
                "source_url": API_URL,
                "collected_at": timezone.now(),
                "mime_type": "application/json",
                "byte_size": len(raw),
                "metadata": {"record": payload, "uf": record["uf"], "esfera": record["esfera"]},
            },
        )
        if created:
            archive_evidence_payload(evidence, payload)
        return evidence, created

    @staticmethod
    def resolve_entity(record, evidence):
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.IBGE, value=record["cod_ibge"],
        ).select_related("entity")[:2])
        if len(matches) > 1:
            return None
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=Entity.Type.PUBLIC_BODY, name=record["nome"],
                description="Ente federado declarante do SICONFI (Tesouro Nacional).",
            )
            EntityIdentifier.objects.create(
                entity=entity, identifier_type=EntityIdentifier.Type.IBGE,
                value=record["cod_ibge"], issuer="IBGE/SICONFI", source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity
