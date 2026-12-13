import csv
import hashlib
import io
import json
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Evidence, IngestionRun, Source


CONNECTOR_VERSION = "0.2.0"
API_BASE = "https://dadosabertos.camara.leg.br/api/v2"
DEPUTIES_SOURCE = "Câmara dos Deputados — Parlamentares e mandatos"
CEAP_SOURCE = "Câmara dos Deputados — Cota Parlamentar"
PROPOSITIONS_SOURCE = "Câmara dos Deputados — Proposições"


class Command(BaseCommand):
    help = "Importa dados oficiais da Câmara usando arquivos de distribuição em lote."

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int, default=2026)
        parser.add_argument("--min-deputados", type=int, default=400)
        parser.add_argument("--delay", type=float, default=1.0)

    def handle(self, *args, **options):
        year = options["ano"]
        minimum = options["min_deputados"]
        delay = options["delay"]
        if year < 2008 or year > timezone.now().year:
            raise CommandError("--ano fora do intervalo disponível para a Cota Parlamentar.")
        if minimum < 400 or minimum > 600:
            raise CommandError("--min-deputados deve ficar entre 400 e 600.")
        if delay < 0.5:
            raise CommandError("O intervalo entre chamadas deve ser de pelo menos 0,5 segundo.")

        deputies_source = self.get_source(
            DEPUTIES_SOURCE,
            "Dados oficiais de deputados federais atualmente em exercício.",
            "https://dadosabertos.camara.leg.br",
            "api",
        )
        ceap_source = self.get_source(
            CEAP_SOURCE,
            "Despesas da Cota Parlamentar; CPF, passageiros e trechos são removidos; CNPJ de fornecedores PJ é preservado.",
            "https://www.camara.leg.br/cotas/",
            "bulk_download",
        )
        propositions_source = self.get_source(
            PROPOSITIONS_SOURCE,
            "Proposições legislativas da Câmara, por ano de apresentação.",
            "https://dadosabertos.camara.leg.br",
            "bulk_download",
        )

        runs = {
            "deputies": self.start_run(deputies_source),
            "ceap": self.start_run(ceap_source),
            "propositions": self.start_run(propositions_source),
        }

        try:
            deputies = self.fetch_current_deputies(delay)
            if len(deputies) < minimum:
                raise CommandError(
                    f"A API retornou {len(deputies)} deputados; mínimo exigido: {minimum}. "
                    "A fonte não será marcada como ativa."
                )
            self.persist_records(
                deputies_source,
                runs["deputies"],
                deputies,
                lambda row: f"CD-DEPUTADO-{row.get('id')}",
                "https://dadosabertos.camara.leg.br/api/v2/deputados",
                "deputy",
            )
            self.finish_run(runs["deputies"], len(deputies), deputies_source)

            # Sanitize any earlier CEAP evidence created before this privacy policy was added.
            ceap_url = f"https://www.camara.leg.br/cotas/Ano-{year}.csv.zip"
            ceap_rows = self.read_zip_csv(ceap_url)
            if not ceap_rows:
                raise CommandError(f"O arquivo CEAP de {year} veio vazio.")
            self.persist_records(
                ceap_source,
                runs["ceap"],
                ceap_rows,
                lambda row: f"CD-CEAP-{row.get('ideDocumento') or self.hash_record(row)}",
                ceap_url,
                "ceap",
            )
            deleted_legacy, cleared_false_redactions = self.cleanup_legacy_ceap_evidence(
                ceap_source, runs["ceap"]
            )
            self.stdout.write(
                f"CEAP legado conciliado: {deleted_legacy} duplicatas removidas; "
                f"{cleared_false_redactions} marcações antigas corrigidas."
            )
            self.finish_run(runs["ceap"], len(ceap_rows), ceap_source)

            propositions_url = (
                f"https://dadosabertos.camara.leg.br/arquivos/proposicoes/csv/"
                f"proposicoes-{year}.csv"
            )
            proposition_rows = self.read_csv_url(propositions_url)
            if not proposition_rows:
                raise CommandError(f"O arquivo de proposições de {year} veio vazio.")
            self.persist_records(
                propositions_source,
                runs["propositions"],
                proposition_rows,
                lambda row: f"CD-PROPOSICAO-{row.get('id') or self.hash_record(row)}",
                propositions_url,
                "proposition",
            )
            self.finish_run(runs["propositions"], len(proposition_rows), propositions_source)

            self.stdout.write(self.style.SUCCESS(
                f"Câmara homologada: {len(deputies)} deputados, "
                f"{len(ceap_rows)} despesas CEAP e {len(proposition_rows)} proposições de {year}."
            ))
        except Exception as exc:
            for run in runs.values():
                if run.status == IngestionRun.Status.RUNNING:
                    run.status = IngestionRun.Status.FAILED
                    run.error_summary = str(exc)[:4000]
                    run.finished_at = timezone.now()
                    run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na importação em lote da Câmara: {exc}") from exc

    @staticmethod
    def get_source(name, description, base_url, access_method):
        source, _ = Source.objects.get_or_create(
            name=name,
            defaults={
                "publisher": "Câmara dos Deputados",
                "description": description,
                "base_url": base_url,
                "access_method": access_method,
                "expected_frequency": "Atualização diária",
            },
        )
        # Keep the catalog accurate when a source already existed in preparation.
        changed = []
        for field, value in (("description", description), ("base_url", base_url), ("access_method", access_method)):
            if getattr(source, field) != value:
                setattr(source, field, value)
                changed.append(field)
        if changed:
            source.save(update_fields=changed + ["updated_at"])
        return source

    @staticmethod
    def start_run(source):
        return IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )

    @staticmethod
    def fetch_current_deputies(delay):
        records = []
        page = 1
        while page <= 10:
            query = urllib.parse.urlencode({"pagina": page, "itens": 100})
            url = f"{API_BASE}/deputados?{query}"
            request = urllib.request.Request(
                url,
                headers={"Accept": "application/json", "User-Agent": "NEXO-OpenData/0.2"},
            )
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                    retry_after = response.headers.get("Retry-After")
            except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
                raise CommandError(f"Falha ao consultar lista de deputados (página {page}): {exc}") from exc
            page_rows = payload.get("dados") if isinstance(payload, dict) else None
            if not isinstance(page_rows, list):
                raise CommandError("Resposta inesperada da API de deputados.")
            records.extend(page_rows)
            if len(page_rows) < 100:
                break
            try:
                wait = max(delay, min(float(retry_after or 0), 30.0))
            except ValueError:
                wait = delay
            time.sleep(wait)
            page += 1
        return records

    @staticmethod
    def download_to_temp(url):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "NEXO-OpenData/0.2", "Accept": "*/*"},
        )
        temp = tempfile.NamedTemporaryFile(prefix="nexo-camara-", suffix=".download", delete=False)
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                length = int(response.headers.get("Content-Length") or 0)
                if length and length > 1_500_000_000:
                    raise CommandError(f"Arquivo excede o limite de segurança de 1,5 GB: {url}")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    temp.write(chunk)
            temp.close()
            return Path(temp.name)
        except Exception:
            temp.close()
            Path(temp.name).unlink(missing_ok=True)
            raise

    @classmethod
    def read_zip_csv(cls, url):
        path = cls.download_to_temp(url)
        try:
            with zipfile.ZipFile(path) as archive:
                csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
                if len(csv_names) != 1:
                    raise CommandError(f"Esperado um CSV no ZIP da Câmara; encontrados {len(csv_names)}.")
                with archive.open(csv_names[0]) as raw:
                    text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                    reader = csv.DictReader(text, delimiter=";")
                    return [cls.sanitize_ceap_record(dict(row)) for row in reader]
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def sanitize_ceap_record(row):
        # The official CEAP file includes personal CPF and passenger/travel fields.
        # Keep supplier identity only when it is a valid CNPJ; discard CPF and passenger data.
        source_bytes = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        source_digest = hashlib.sha256(source_bytes).hexdigest()
        removed_fields = []
        for key in list(row):
            normalized = key.strip().lower()
            if normalized in {"cpf", "txtpassageiro", "txttrecho"}:
                if row.get(key):
                    removed_fields.append(key)
                    row.pop(key, None)
            elif normalized == "txtcnpjcpf":
                digits = "".join(ch for ch in str(row.get(key) or "") if ch.isdigit())
                if len(digits) != 14:
                    if digits:
                        row[key] = ""
                        removed_fields.append(key)
                    for supplier_key in list(row):
                        if supplier_key.strip().lower() == "txtfornecedor" and row.get(supplier_key):
                            row[supplier_key] = ""
                            removed_fields.append(supplier_key)
        if removed_fields:
            row["_nexo_redacted_fields"] = sorted(set(removed_fields))
            row["_nexo_source_record_sha256"] = source_digest
        return row

    @classmethod
    def read_csv_url(cls, url):
        path = cls.download_to_temp(url)
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter=";")
                return [dict(row) for row in reader]
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def cleanup_legacy_ceap_evidence(source, run):
        # Use Django's portable ORM so the same cleanup is exercised on SQLite in CI
        # and PostgreSQL in production. The current import is the authoritative replacement
        # for matching external IDs; unrelated legacy evidence is retained.
        sanitized = (
            Evidence.objects.filter(source=source, ingestion_run=run)
            .exclude(external_id__isnull=True)
            .exclude(external_id="")
        )
        legacy_duplicates = (
            Evidence.objects.filter(
                source=source,
                external_id__in=sanitized.values("external_id"),
            )
            .exclude(ingestion_run=run)
            .exclude(external_id__isnull=True)
            .exclude(external_id="")
            .order_by("pk")
        )
        deleted = 0
        last_pk = None
        while True:
            batch_query = legacy_duplicates
            if last_pk is not None:
                batch_query = batch_query.filter(pk__gt=last_pk)
            batch = list(batch_query.order_by("pk")[:250])
            if not batch:
                break

            with transaction.atomic():
                for legacy in batch:
                    replacement = sanitized.filter(
                        external_id=legacy.external_id
                    ).order_by("-collected_at", "-pk").first()
                    if replacement is None:
                        continue

                    # Repoint every supported evidence association before deleting the
                    # superseded row. M2M add() is conflict-safe; FK updates preserve
                    # identifiers, primary public roles, and identity-review candidates.
                    replacement.entities.add(*legacy.entities.all())
                    replacement.relationships.add(*legacy.relationships.all())
                    replacement.alerts.add(*legacy.alerts.all())
                    replacement.investigation_cases.add(*legacy.investigation_cases.all())
                    replacement.public_roles.add(*legacy.public_roles.all())
                    legacy.entity_identifiers.update(source_evidence=replacement)
                    legacy.primary_public_roles.update(primary_evidence=replacement)
                    legacy.resolution_candidates_a.update(evidence_a=replacement)
                    legacy.resolution_candidates_b.update(evidence_b=replacement)
                    legacy.delete()
                    deleted += 1
            last_pk = batch[-1].pk

        # Do not erase redaction provenance from records absent in the current official
        # file: without a matching replacement, the system cannot prove those markers
        # were false positives.
        return deleted, 0

    @classmethod
    def sanitize_existing_ceap_evidence(cls, source):
        # Keyset pagination avoids server-side cursors while updating rows through PgBouncer.
        last_pk = None
        while True:
            batch_query = Evidence.objects.filter(source=source)
            if last_pk is not None:
                batch_query = batch_query.filter(pk__gt=last_pk)
            batch = list(batch_query.order_by("pk")[:500])
            if not batch:
                break

            pending_updates = []
            pending_by_digest = {}
            pending_ids = set()
            for evidence in batch:
                metadata = dict(evidence.metadata or {})
                record = metadata.get("record")
                if not isinstance(record, dict):
                    continue
                existing_redaction = dict(metadata.get("redaction") or {})
                sanitized = cls.sanitize_ceap_record(dict(record))
                removed = sanitized.pop("_nexo_redacted_fields", [])
                source_digest = sanitized.pop("_nexo_source_record_sha256", None)
                canonical = json.dumps(sanitized, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
                sanitized_digest = hashlib.sha256(canonical).hexdigest()
                if not removed and not existing_redaction:
                    continue
                if evidence.sha256 == sanitized_digest and not removed:
                    continue

                original_digest = existing_redaction.get("source_record_sha256") or source_digest or evidence.sha256
                duplicate = Evidence.objects.filter(source=source, sha256=sanitized_digest).exclude(pk=evidence.pk).first()
                if duplicate is None:
                    duplicate = pending_by_digest.get(sanitized_digest)
                if duplicate is not None:
                    duplicate.relationships.add(*evidence.relationships.all())
                    duplicate.public_roles.add(*evidence.public_roles.all())
                    duplicate.alerts.add(*evidence.alerts.all())
                    evidence.entity_identifiers.update(source_evidence=duplicate)
                    evidence.primary_public_roles.update(primary_evidence=duplicate)
                    duplicate_metadata = dict(duplicate.metadata or {})
                    duplicate_metadata["redaction"] = {
                        "removed_fields": sorted(set(
                            (duplicate_metadata.get("redaction") or {}).get("removed_fields", []) + removed
                        )),
                        "policy": "CPF e dados de passageiros/trechos removidos; fornecedor PF minimizado.",
                        "source_record_sha256": original_digest,
                        "note": "O SHA-256 da evidência representa o registro sanitizado; o hash original foi preservado aqui.",
                    }
                    duplicate.metadata = duplicate_metadata
                    if duplicate.pk not in pending_ids:
                        duplicate.save(update_fields=["metadata"])
                    evidence.delete()
                    continue

                metadata["record"] = sanitized
                metadata["redaction"] = {
                    "removed_fields": sorted(set(existing_redaction.get("removed_fields", []) + removed)),
                    "policy": "CPF e dados de passageiros/trechos removidos; fornecedor PF minimizado.",
                    "source_record_sha256": original_digest,
                    "note": "O SHA-256 da evidência representa o registro sanitizado; o hash original foi preservado aqui.",
                }
                archive = dict(metadata.get("_archive") or {})
                archive.update({
                    "sha256": sanitized_digest,
                    "byte_size": len(canonical),
                    "mime_type": "application/json",
                })
                metadata["_archive"] = archive
                evidence.metadata = metadata
                evidence.sha256 = sanitized_digest
                evidence.byte_size = len(canonical)
                evidence.storage_key = f"postgres-jsonb:{sanitized_digest}"
                pending_updates.append(evidence)
                pending_by_digest[sanitized_digest] = evidence
                pending_ids.add(evidence.pk)

            if pending_updates:
                Evidence.objects.bulk_update(
                    pending_updates,
                    ["metadata", "sha256", "byte_size", "storage_key"],
                    batch_size=500,
                )
            last_pk = batch[-1].pk

    @staticmethod
    def hash_record(record):
        payload = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def persist_records(self, source, run, records, external_id, source_url, record_type):
        before = Evidence.objects.filter(source=source).count()
        batch = []
        collected_at = timezone.now()
        for row in records:
            redacted_fields = row.pop("_nexo_redacted_fields", [])
            source_record_digest = row.pop("_nexo_source_record_sha256", None)
            canonical = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            digest = hashlib.sha256(canonical).hexdigest()
            metadata = {
                "record": row,
                "record_type": record_type,
                "connector_version": CONNECTOR_VERSION,
                "hash_algorithm": "SHA-256",
                "redaction": {
                    "removed_fields": redacted_fields,
                    "policy": "CPF e dados de passageiros/trechos removidos; fornecedor PF minimizado.",
                    "source_record_sha256": source_record_digest,
                } if redacted_fields else None,
                "_archive": {
                    "backend": "postgres-jsonb",
                    "sha256": digest,
                    "byte_size": len(canonical),
                    "mime_type": "application/json",
                },
            }
            batch.append(Evidence(
                source=source,
                ingestion_run=run,
                external_id=str(external_id(row))[:240],
                source_url=source_url,
                collected_at=collected_at,
                sha256=digest,
                mime_type="application/json",
                byte_size=len(canonical),
                storage_key=f"postgres-jsonb:{digest}",
                metadata=metadata,
            ))
            if len(batch) >= 500:
                with transaction.atomic():
                    Evidence.objects.bulk_create(batch, batch_size=500, ignore_conflicts=True)
                batch.clear()
        if batch:
            with transaction.atomic():
                Evidence.objects.bulk_create(batch, batch_size=500, ignore_conflicts=True)
        after = Evidence.objects.filter(source=source).count()
        run.records_seen = len(records)
        run.records_created = max(0, after - before)
        run.save(update_fields=["records_seen", "records_created"])

    @staticmethod
    def finish_run(run, records_seen, source):
        if records_seen < 1:
            raise CommandError(f"Nenhum registro importado para {source.name}.")
        run.records_seen = records_seen
        run.records_created = Evidence.objects.filter(ingestion_run=run).count()
        run.status = IngestionRun.Status.SUCCEEDED
        run.finished_at = timezone.now()
        run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
        source.status = Source.Status.ACTIVE
        source.last_success_at = timezone.now()
        source.save(update_fields=["status", "last_success_at"])
