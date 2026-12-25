import csv
import hashlib
import io
import json
import urllib.error
import urllib.request
import zipfile
from tempfile import TemporaryFile

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.source_activation import mark_source_success
from core.models import (
    Entity,
    EntityIdentifier,
    Evidence,
    IngestionRun,
    PublicRole,
    Relationship,
    Source,
)


DATASET_URL = "https://dadosabertos.tse.jus.br/dataset/candidatos-{year}"
ARCHIVE_URL = "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_{year}.zip"
SOURCE_NAME = "TSE — Dados Abertos de Candidaturas"
CONNECTOR_VERSION = "1.0.0"
PUBLIC_FIELDS = (
    "ANO_ELEICAO",
    "NR_TURNO",
    "SG_UF",
    "SG_UE",
    "NM_UE",
    "CD_CARGO",
    "DS_CARGO",
    "SQ_CANDIDATO",
    "NR_CANDIDATO",
    "NM_CANDIDATO",
    "NM_URNA_CANDIDATO",
    "NM_SOCIAL_CANDIDATO",
    "SG_PARTIDO",
    "NM_PARTIDO",
    "DS_SITUACAO_CANDIDATURA",
    "DS_DETALHE_SITUACAO_CAND",
    "DS_SIT_TOT_TURNO",
)


class Command(BaseCommand):
    help = "Importa candidaturas eleitorais do arquivo oficial do TSE."

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int, default=2026)
        parser.add_argument("--limite-registros", type=int, default=0)
        parser.add_argument("--timeout", type=int, default=120)

    def handle(self, *args, **options):
        year = options["ano"]
        limit = options["limite_registros"]
        timeout = options["timeout"]
        if year < 1994 or year > timezone.now().year + 1:
            raise CommandError("--ano fora do intervalo suportado (1994 até o próximo ano).")
        if limit < 0 or limit > 5000000:
            raise CommandError("--limite-registros deve ser zero (sem limite) ou até 5.000.000.")
        if timeout < 5 or timeout > 600:
            raise CommandError("--timeout deve ficar entre 5 e 600 segundos.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Tribunal Superior Eleitoral — Assessoria de Gestão Eleitoral",
                "description": (
                    "Dados abertos nacionais de candidaturas, cargos disputados, "
                    "partidos e situação eleitoral publicados pelo TSE."
                ),
                "base_url": "https://dadosabertos.tse.jus.br/",
                "access_method": "bulk_download",
                "expected_frequency": "Atualização publicada pelo TSE; quatro vezes ao dia em 2026.",
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        archive_url = ARCHIVE_URL.format(year=year)
        try:
            archive = self.download_archive(archive_url, timeout)
            with archive:
                with zipfile.ZipFile(archive) as zipped:
                    csv_names = [
                        name for name in zipped.namelist()
                        if name.lower().endswith(".csv") and "consulta_cand" in name.lower()
                    ]
                    if not csv_names:
                        csv_names = [name for name in zipped.namelist() if name.lower().endswith(".csv")]
                    if not csv_names:
                        raise CommandError("O arquivo do TSE não contém CSV de candidaturas.")

                    stop = False
                    for file_name in csv_names:
                        with zipped.open(file_name) as binary:
                            text_stream = io.TextIOWrapper(binary, encoding="latin-1", newline="")
                            reader = csv.DictReader(text_stream, delimiter=";")
                            if not reader.fieldnames:
                                raise CommandError(f"CSV sem cabeçalho: {file_name}")
                            for row_number, raw_row in enumerate(reader, start=2):
                                seen += 1
                                record = self.select_public_fields(raw_row)
                                if not record.get("SQ_CANDIDATO") or not record.get("NM_CANDIDATO"):
                                    continue
                                created += int(self.save_candidate(
                                    source, run, year, file_name, row_number, record,
                                ))
                                if limit and seen >= limit:
                                    stop = True
                                    break
                        if stop:
                            break

            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "status", "records_seen", "records_created", "finished_at",
            ])
            mark_source_success(source, seen)
            self.stdout.write(self.style.SUCCESS(
                f"TSE {year}: linhas lidas {seen}; novas evidências {created}; "
                f"arquivos CSV processados {len(csv_names)}."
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
            raise CommandError(f"Falha na coleta de candidaturas do TSE: {exc}") from exc

    def download_archive(self, url, timeout):
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/zip, application/octet-stream",
                "User-Agent": "NEXO/1.0 (public-data research)",
            },
            method="GET",
        )
        temporary_file = TemporaryFile()
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    temporary_file.write(chunk)
            temporary_file.seek(0)
            return temporary_file
        except urllib.error.HTTPError as exc:
            temporary_file.close()
            raise CommandError(f"TSE respondeu HTTP {exc.code} ao disponibilizar o arquivo.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            temporary_file.close()
            raise CommandError(f"Falha ao baixar arquivo do TSE: {exc}") from exc

    @staticmethod
    def select_public_fields(raw_row):
        normalized = {}
        for key, value in raw_row.items():
            if key is None:
                continue
            canonical = key.lstrip("\ufeff").strip().upper()
            if canonical in PUBLIC_FIELDS:
                normalized[canonical] = (value or "").strip()
        return {field: normalized.get(field, "") for field in PUBLIC_FIELDS}

    @staticmethod
    def _valid_name(value):
        """O TSE usa marcadores como '#NULO' e '#NE' para dado ausente/ocultado."""
        text = (value or "").strip()
        if not text or text.startswith("#") or text.upper() in {"NULO", "NÃO INFORMADO", "NAO INFORMADO"}:
            return ""
        return text

    def _candidate_name(self, record, candidate_id):
        return (
            self._valid_name(record.get("NM_SOCIAL_CANDIDATO"))
            or self._valid_name(record.get("NM_CANDIDATO"))
            or candidate_id
        )

    def save_candidate(self, source, run, year, file_name, row_number, record):
        normalized_year = record.get("ANO_ELEICAO") or str(year)
        candidate_id = record["SQ_CANDIDATO"]
        external_id = f"TSE:{normalized_year}:{candidate_id}"
        evidence_record = {
            "record": record,
            "source_context": {
                "dataset_url": DATASET_URL.format(year=normalized_year),
                "archive_url": ARCHIVE_URL.format(year=normalized_year),
                "file_name": file_name,
                "row_number": row_number,
                "license": "Creative Commons Atribuição (conforme catálogo de Dados Abertos do TSE).",
                "connector_version": CONNECTOR_VERSION,
            },
        }
        canonical = json.dumps(
            evidence_record, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()

        with transaction.atomic():
            evidence, evidence_created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": external_id,
                    "source_url": ARCHIVE_URL.format(year=normalized_year),
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {
                        **evidence_record,
                        "hash_algorithm": "SHA-256",
                        "hash_scope": "JSON canônico dos campos públicos selecionados do CSV; não representa bytes originais do ZIP/CSV.",
                    },
                },
            )
            archive_evidence_payload(evidence, canonical)
            identifier_value = f"{normalized_year}:{candidate_id}"
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.ELECTORAL,
                    value=identifier_value,
                    issuer="TSE",
                    entity__entity_type=Entity.Type.PERSON,
                ).select_related("entity")[:2]
            )
            if len(matches) > 1:
                raise CommandError(
                    f"Identificador eleitoral duplicado no banco: {identifier_value}."
                )
            if matches:
                person = matches[0].entity
                correct_name = self._candidate_name(record, candidate_id)
                if person.name.startswith("#") and correct_name != person.name:
                    person.name = correct_name
                    person.save(update_fields=["name", "updated_at"])
            else:
                person = Entity.objects.create(
                    entity_type=Entity.Type.PERSON,
                    name=self._candidate_name(record, candidate_id),
                    description="Candidatura registrada na base oficial do TSE; não comprova exercício de mandato.",
                )
                EntityIdentifier.objects.create(
                    entity=person,
                    identifier_type=EntityIdentifier.Type.ELECTORAL,
                    value=identifier_value,
                    issuer="TSE",
                    source_evidence=evidence,
                )
            person.source_evidence.add(evidence)

            office = record.get("DS_CARGO") or "Cargo não informado"
            electoral_unit = record.get("NM_UE") or record.get("SG_UE") or record.get("SG_UF") or "Unidade não informada"
            state = record.get("SG_UF") or ""
            position_name = f"Candidatura: {office} — {electoral_unit}/{state} — {normalized_year} — Turno {record.get('NR_TURNO') or 'não informado'}"
            position, _ = Entity.objects.get_or_create(
                entity_type=Entity.Type.OTHER,
                name=position_name,
                defaults={
                    "description": (
                        "Representação de cargo/unidade eleitoral para registrar candidatura. "
                        "Não significa que a pessoa foi eleita ou exerceu o cargo."
                    ),
                },
            )
            result_status = (record.get("DS_SIT_TOT_TURNO") or "").strip().upper()
            if result_status.startswith("ELEITO"):
                relationship_type = "eleito_para"
            elif result_status.startswith("SUPLENTE"):
                relationship_type = "suplente_para"
            else:
                relationship_type = "candidatou_se"
            relationship, _ = Relationship.objects.get_or_create(
                source_entity=person,
                target_entity=position,
                relationship_type=relationship_type,
                defaults={
                    "description": (
                        f"Ano {normalized_year}; turno {record.get('NR_TURNO') or 'não informado'}; "
                        f"partido {record.get('SG_PARTIDO') or 'não informado'}; "
                        f"situação publicada: {record.get('DS_SIT_TOT_TURNO') or record.get('DS_SITUACAO_CANDIDATURA') or 'não informada'}."
                    ),
                    "status": Relationship.Status.OBSERVED,
                },
            )
            relationship.evidence.add(evidence)

            public_role_category = {
                "eleito_para": PublicRole.Category.ELECTED_RESULT,
                "suplente_para": PublicRole.Category.SUBSTITUTE_RESULT,
                "candidatou_se": PublicRole.Category.CANDIDACY,
            }[relationship_type]
            public_role, _ = PublicRole.objects.get_or_create(
                person=person,
                organization=None,
                role_name=position_name,
                category=public_role_category,
                valid_from=None,
                valid_to=None,
                defaults={
                    "primary_evidence": evidence,
                    "metadata": {
                        "year": str(normalized_year),
                        "turn": str(record.get("NR_TURNO") or ""),
                        "candidate_id": str(candidate_id),
                        "party": str(record.get("SG_PARTIDO") or ""),
                        "published_result": str(
                            record.get("DS_SIT_TOT_TURNO")
                            or record.get("DS_SITUACAO_CANDIDATURA")
                            or ""
                        ),
                        "interpretation": (
                            "Resultado/candidatura eleitoral publicado pelo TSE. "
                            "Não comprova posse, diplomação ou exercício efetivo do mandato."
                        ),
                    },
                },
            )
            public_role.evidence.add(evidence)
        return evidence_created

