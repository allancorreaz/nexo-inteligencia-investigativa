"""Base compartilhada para coletores de cadastros oficiais de autoridades.

Usada por Executivo federal, STF e partidos (TSE): fontes oficiais
públicas sem API estável/sem chave. Cada registro vira evidência com
SHA-256 sobre JSON canônico, entidade, identificador oficial cauteloso
(nome + cargo/legenda, sem consolidação automática) e PublicRole quando
aplicável. Cargo documentado não é indício de irregularidade.
"""

import hashlib
import json
import urllib.error
import urllib.request

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import (
    Entity,
    EntityIdentifier,
    Evidence,
    IngestionRun,
    PublicRole,
    Source,
)

try:  # Presente no remoto; ausente neste clone local mais antigo.
    from core.source_activation import mark_source_success
except ImportError:  # pragma: no cover
    mark_source_success = None


def fetch_text(url, timeout=60):
    request = urllib.request.Request(
        url,
        headers={"Accept": "text/html", "User-Agent": "NEXO/1.0 (public-data research)"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise CommandError(f"Falha ao acessar fonte oficial {url}: {exc}") from exc


class RosterCollector:
    """Mixin de comando: run, evidência, entidade e cargo público."""

    source_name = ""
    publisher = ""
    description = ""
    base_url = ""
    access_method = "official_page"
    expected_frequency = "Revisar mensalmente; cargos mudam por nomeação/eleição."
    connector_version = "1.0.0"

    def run_collection(self, records, summary_label):
        source, _ = Source.objects.get_or_create(
            name=self.source_name,
            defaults={
                "publisher": self.publisher,
                "description": self.description,
                "base_url": self.base_url,
                "access_method": self.access_method,
                "expected_frequency": self.expected_frequency,
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=self.connector_version,
        )
        seen = created = 0
        try:
            for record in records:
                seen += 1
                created += int(self.save_record(source, run, record))
            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_seen", "records_created", "finished_at"])
            if mark_source_success is not None:
                mark_source_success(source, seen)
            elif seen > 0:
                source.last_success_at = timezone.now()
                source.status = Source.Status.ACTIVE
                source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"{summary_label}: registros consultados {seen}; novas evidências {created}."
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
            raise CommandError(f"Falha na coleta de {summary_label}: {exc}") from exc

    def save_record(self, source, run, record):
        document = {
            "record": {k: (v.isoformat() if hasattr(v, "isoformat") else v)
                       for k, v in record.items()},
            "source": self.source_name,
            "source_url": record.get("source_url") or self.base_url,
            "hash_scope": "JSON canônico dos campos públicos selecionados do cadastro oficial.",
            "interpretation": (
                "Cargo/registro documentado em fonte oficial pública; não é, "
                "por si só, indício de irregularidade."
            ),
        }
        canonical = json.dumps(
            document, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()
        with transaction.atomic():
            evidence, evidence_created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": record.get("external_id", ""),
                    "source_url": document["source_url"],
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {**document, "hash_algorithm": "SHA-256"},
                },
            )
            archive_evidence_payload(evidence, canonical)
            entity = self._entity(evidence, record)
            if record.get("role_name") and entity.entity_type == Entity.Type.PERSON:
                org = None
                if record.get("organization"):
                    org = self._entity(evidence, {
                        "name": record["organization"],
                        "entity_type": Entity.Type.PUBLIC_BODY,
                        "identifier": record.get("organization"),
                        "identifier_issuer": self.source_name,
                        "entity_description": "Órgão público do cadastro oficial.",
                    })
                role, _ = PublicRole.objects.get_or_create(
                    person=entity,
                    organization=org,
                    role_name=record["role_name"],
                    category=record.get("role_category", PublicRole.Category.OTHER),
                    valid_from=record.get("valid_from"),
                    defaults={
                        "appointment_type": record.get("appointment_type", ""),
                        "primary_evidence": evidence,
                        "metadata": {
                            "party": record.get("party", ""),
                            "source_url": document["source_url"],
                            "reviewed_at": record.get("reviewed_at", ""),
                        },
                    },
                )
                role.evidence.add(evidence)
            if record.get("president_name"):
                president = self._entity(evidence, {
                    "name": record["president_name"].title(),
                    "entity_type": Entity.Type.PERSON,
                    "identifier": f"{record['president_name']}|{record.get('sigla','')}",
                    "identifier_issuer": "TSE — Presidente nacional de partido",
                    "entity_description": "Presidente nacional de partido conforme TSE.",
                })
                role, _ = PublicRole.objects.get_or_create(
                    person=president,
                    organization=entity,
                    role_name=f"Presidente nacional — {record.get('sigla','')}",
                    category=PublicRole.Category.OTHER,
                    defaults={"primary_evidence": evidence,
                              "metadata": {"source_url": document["source_url"]}},
                )
                role.evidence.add(evidence)
        return evidence_created

    @staticmethod
    def _entity(evidence, record):
        name = (record.get("name") or "").strip()
        identifier = (record.get("identifier") or name).strip()
        issuer = record.get("identifier_issuer") or "Cadastro oficial"
        entity_type = record.get("entity_type", Entity.Type.PERSON)
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.OFFICIAL,
            value=identifier,
            issuer=issuer,
            entity__entity_type=entity_type,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            raise CommandError(f"Identificador duplicado em {issuer}: {identifier}.")
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=entity_type,
                name=name,
                description=record.get("entity_description", ""),
            )
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=identifier,
                issuer=issuer,
                source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity
