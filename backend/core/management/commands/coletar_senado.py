import hashlib
import json
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import (
    Entity, EntityIdentifier, Evidence, IngestionRun, PublicRole, Relationship, Source,
)
from core.source_activation import mark_source_success

API_URL = "https://legis.senado.leg.br/dadosabertos/senador/lista/atual.json"
SOURCE_NAME = "Senado Federal — Senadores em exercício"
CONNECTOR_VERSION = "1.0.0"


class Command(BaseCommand):
    help = "Coleta senadores em exercício da API de Dados Abertos do Senado Federal (sem chave)."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=45)
        parser.add_argument("--uf", default="", help="Filtrar por UF (ex.: RJ).")

    def handle(self, *args, **options):
        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Senado Federal",
                "description": "Senadores em exercício, partido, UF e mandato, da API oficial de Dados Abertos Legislativos.",
                "base_url": "https://legis.senado.leg.br/dadosabertos",
                "access_method": "rest_api",
                "expected_frequency": "Atualização diária pela API oficial; coleta semanal basta.",
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source, status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(), connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        try:
            payload = self.fetch_json(options["timeout"])
            records = self.parse_payload(payload)
            if options["uf"]:
                records = [r for r in records if r["uf"] == options["uf"].upper()]
            if not records:
                raise CommandError("A API do Senado não retornou senadores em exercício.")
            senate = self.ensure_senate()
            for record in records:
                seen += 1
                evidence, was_created = self.persist_evidence(source, run, record)
                created += int(was_created)
                person = self.resolve_senator(record, evidence)
                if person:
                    self.create_mandate(person, senate, record, evidence)
            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_seen", "records_created", "finished_at"])
            mark_source_success(source, seen)
            self.stdout.write(self.style.SUCCESS(
                f"Senado concluído: {seen} senadores em exercício; {created} novas evidências."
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
            raise CommandError(f"Falha na coleta do Senado: {exc}") from exc

    def fetch_json(self, timeout):
        request = urllib.request.Request(
            API_URL,
            headers={"Accept": "application/json", "User-Agent": "NEXO-Inteligencia-Investigativa/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError(f"Não foi possível acessar a API do Senado: {exc}") from exc

    @staticmethod
    def parse_payload(payload):
        root = (payload or {}).get("ListaParlamentarEmExercicio") or {}
        items = ((root.get("Parlamentares") or {}).get("Parlamentar")) or []
        if isinstance(items, dict):
            items = [items]
        records = []
        for item in items:
            ident = item.get("IdentificacaoParlamentar") or {}
            code = str(ident.get("CodigoParlamentar") or "").strip()
            name = str(ident.get("NomeCompletoParlamentar") or ident.get("NomeParlamentar") or "").strip()
            if not code or not name:
                continue
            mandate = item.get("Mandato") or {}
            records.append({
                "senador_id": code,
                "nome": name,
                "nome_parlamentar": str(ident.get("NomeParlamentar") or "").strip(),
                "partido": str(ident.get("SiglaPartidoParlamentar") or "").strip(),
                "uf": str(ident.get("UfParlamentar") or "").strip().upper(),
                "mandato": mandate,
                "record": item,
            })
        return records

    @staticmethod
    def ensure_senate():
        senate, _ = Entity.objects.get_or_create(
            entity_type=Entity.Type.PUBLIC_BODY, name="Senado Federal",
            defaults={"description": "Casa legislativa federal (Senado)."},
        )
        return senate

    def persist_evidence(self, source, run, record):
        payload = record["record"]
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        evidence, created = Evidence.objects.get_or_create(
            source=source, sha256=digest,
            defaults={
                "ingestion_run": run,
                "external_id": f"SENADOR:{record['senador_id']}",
                "source_url": f"https://legis.senado.leg.br/dadosabertos/senador/{record['senador_id']}.json",
                "collected_at": timezone.now(),
                "mime_type": "application/json",
                "byte_size": len(raw),
                "metadata": {"record": payload, "partido": record["partido"], "uf": record["uf"]},
            },
        )
        if created:
            archive_evidence_payload(evidence, payload)
        return evidence, created

    @staticmethod
    def resolve_senator(record, evidence):
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.OFFICIAL, issuer="Senado Federal",
            value=record["senador_id"], entity__entity_type=Entity.Type.PERSON,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            return None
        if matches:
            person = matches[0].entity
        else:
            person = Entity.objects.create(
                entity_type=Entity.Type.PERSON, name=record["nome"],
                description="Senador identificado pelo cadastro oficial do Senado Federal.",
            )
            EntityIdentifier.objects.create(
                entity=person, identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=record["senador_id"], issuer="Senado Federal", source_evidence=evidence,
            )
        person.source_evidence.add(evidence)
        return person

    @staticmethod
    def create_mandate(person, senate, record, evidence):
        role_name = f"Senador — {record['partido'] or 'partido não informado'}/{record['uf'] or 'UF não informada'}"
        role, _ = PublicRole.objects.get_or_create(
            person=person, organization=senate, role_name=role_name,
            category=PublicRole.Category.ELECTED_MANDATE, valid_from=None, valid_to=None,
            defaults={
                "status": PublicRole.Status.DOCUMENTED, "primary_evidence": evidence,
                "metadata": {"partido": record["partido"], "uf": record["uf"], "mandato": record["mandato"]},
            },
        )
        role.evidence.add(evidence)
        relation, _ = Relationship.objects.get_or_create(
            source_entity=person, target_entity=senate,
            relationship_type="mandato_documentado_em", valid_from=None,
            defaults={
                "description": "Mandato de senador em exercício documentado na API do Senado Federal.",
                "status": Relationship.Status.OBSERVED,
            },
        )
        relation.evidence.add(evidence)
