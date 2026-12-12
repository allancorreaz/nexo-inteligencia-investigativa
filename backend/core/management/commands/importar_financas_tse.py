import csv
import hashlib
import io
import re
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload, canonical_json_bytes
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source


CDN_BASE = "https://cdn.tse.jus.br/estatistica/sead/odsele/prestacao_contas"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")
UF_CODES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT",
    "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO",
    "RR", "SC", "SP", "SE", "TO",
}
FAMILY_PREFIXES = {
    "receitas": "receitas_candidatos_{year}_",
    "despesas-contratadas": "despesas_contratadas_candidatos_{year}_",
    "despesas-pagas": "despesas_pagas_candidatos_{year}_",
}
CONNECTOR_VERSION = "1.0.0"


class Command(BaseCommand):
    help = (
        "Importa receitas ou despesas de campanha do TSE, preservando apenas campos "
        "necessários e descartando CPFs e dados pessoais sensíveis."
    )

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int, required=True)
        parser.add_argument("--familia", choices=tuple(FAMILY_PREFIXES), required=True)
        parser.add_argument("--arquivo", help="ZIP oficial já baixado.")
        parser.add_argument("--download", action="store_true", help="Baixa o ZIP oficial do CDN do TSE.")
        parser.add_argument("--uf", help="UF para selecionar somente o arquivo estadual.")
        parser.add_argument("--candidate-id", action="append", dest="candidate_ids", help="SQ_CANDIDATO; pode ser repetido.")
        parser.add_argument("--todos-registros", action="store_true", help="Permite importar todos os registros do arquivo nacional.")
        parser.add_argument("--max-registros", type=int, default=0, help="Máximo de lançamentos correspondentes; 0 = sem limite.")
        parser.add_argument("--source-url", help="URL oficial do conjunto ou arquivo de origem.")

    def handle(self, *args, **options):
        year = options["ano"]
        family = options["familia"]
        if year < 2000 or year > 2100:
            raise CommandError("--ano inválido.")
        if bool(options["arquivo"]) == bool(options["download"]):
            raise CommandError("Informe exatamente uma opção: --arquivo ou --download.")
        if options["max_registros"] < 0:
            raise CommandError("--max-registros não pode ser negativo.")

        uf = (options.get("uf") or "").strip().upper()
        if uf and uf not in UF_CODES:
            raise CommandError("--uf deve ser uma sigla oficial de UF.")
        candidate_ids = {str(value).strip() for value in (options.get("candidate_ids") or []) if str(value).strip()}
        if not uf and not candidate_ids and not options["todos_registros"]:
            raise CommandError("Informe --uf, --candidate-id ou --todos-registros para controlar o volume da importação.")

        dataset_url = f"https://dadosabertos.tse.jus.br/dataset/prestacao-de-contas-eleitorais-{year}"
        download_url = f"{CDN_BASE}/prestacao_de_contas_eleitorais_candidatos_{year}.zip"
        source_url = options.get("source_url") or dataset_url
        source_name = f"TSE — Prestação de Contas Eleitorais — {family}"
        source, _ = Source.objects.get_or_create(
            name=source_name,
            defaults={
                "publisher": "Tribunal Superior Eleitoral — ASEPA",
                "description": (
                    f"Prestação de contas eleitorais de candidatos, família {family}; "
                    "dados de receitas/despesas publicados pelo SPCE."
                ),
                "base_url": "https://dadosabertos.tse.jus.br/group/prestacao-de-contas-eleitorais",
                "access_method": "bulk_download",
                "expected_frequency": "Por eleição; atualização conforme geração de arquivos do SPCE.",
            },
        )
        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )
        rows_seen = rows_matched = evidence_created = malformed = 0
        try:
            with tempfile.TemporaryDirectory(prefix="nexo-tse-finance-") as temp_dir:
                if options["download"]:
                    archive_path = Path(temp_dir) / f"prestacao_contas_{year}.zip"
                    self.download_archive(download_url, archive_path)
                else:
                    archive_path = Path(options["arquivo"]).expanduser()
                    if not archive_path.is_file():
                        raise CommandError(f"Arquivo não encontrado: {archive_path}")

                with zipfile.ZipFile(archive_path) as archive:
                    members = self.select_members(
                        archive,
                        family=family,
                        year=year,
                        uf=uf,
                        has_candidate_filter=bool(candidate_ids),
                    )
                    if not members:
                        raise CommandError("Nenhum CSV da família/UF solicitada foi encontrado no ZIP.")

                    for member in members:
                        with archive.open(member, "r") as binary_stream:
                            text_stream = io.TextIOWrapper(binary_stream, encoding="latin-1", newline="")
                            reader = csv.DictReader(text_stream, delimiter=";", quotechar='"')
                            if not reader.fieldnames:
                                continue
                            normalized_headers = [str(item or "").strip().upper() for item in reader.fieldnames]
                            reader.fieldnames = normalized_headers
                            for row_number, raw_row in enumerate(reader, start=2):
                                rows_seen += 1
                                row = {
                                    str(key or "").strip().upper(): str(value or "").strip()
                                    for key, value in raw_row.items()
                                    if key is not None
                                }
                                parsed = self.parse_record(row, year, family)
                                if parsed is None:
                                    malformed += 1
                                    continue
                                if candidate_ids and parsed["sq_candidato"] not in candidate_ids:
                                    continue
                                rows_matched += 1
                                evidence_created += int(self.save_record(
                                    source=source,
                                    run=run,
                                    parsed=parsed,
                                    source_url=source_url,
                                    download_url=download_url,
                                    source_file=Path(member).name,
                                    row_number=row_number,
                                ))
                                if options["max_registros"] and rows_matched >= options["max_registros"]:
                                    break
                        if options["max_registros"] and rows_matched >= options["max_registros"]:
                            break

            run.records_seen = rows_matched
            run.records_created = evidence_created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"TSE {family} concluído. Linhas lidas: {rows_seen}; correspondentes: {rows_matched}; "
                f"novas evidências: {evidence_created}; linhas inválidas: {malformed}."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.records_seen = rows_matched
            run.records_created = evidence_created
            run.finished_at = timezone.now()
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na importação financeira do TSE: {exc}") from exc

    @staticmethod
    def download_archive(url, destination):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "NEXO-Inteligencia-Investigativa/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response, destination.open("wb") as output:
                shutil.copyfileobj(response, output, length=1024 * 1024)
        except Exception as exc:
            raise CommandError(f"Não foi possível baixar o arquivo oficial do TSE: {exc}") from exc

    @staticmethod
    def select_members(archive, family, year, uf, has_candidate_filter):
        prefix = FAMILY_PREFIXES[family].format(year=year).lower()
        candidates = [
            name for name in archive.namelist()
            if not name.endswith("/")
            and name.lower().endswith(".csv")
            and prefix in Path(name).name.lower()
        ]
        if family == "receitas":
            candidates = [
                name for name in candidates
                if "doador_originario" not in Path(name).name.lower()
            ]
        if uf:
            suffix = f"_{uf.lower()}.csv"
            return [name for name in candidates if Path(name).name.lower().endswith(suffix)]

        national = [
            name for name in candidates
            if Path(name).name.lower().endswith("_brasil.csv")
        ]
        if national:
            return national
        br_files = [
            name for name in candidates
            if Path(name).name.lower().endswith("_br.csv")
        ]
        if br_files:
            return br_files
        if has_candidate_filter:
            return candidates
        return candidates

    @classmethod
    def parse_record(cls, row, year, family):
        candidate_id = cls.first(row, "SQ_CANDIDATO")
        counterparty_name = ""
        counterparty_document = ""
        amount_value = ""
        date_value = ""
        description = ""
        launch_id = ""

        if family == "receitas":
            counterparty_document = cls.first(row, "NR_CPF_CNPJ_DOADOR", "NR_CPF_CNPJ_DOADOR_ORIGINARIO")
            counterparty_name = cls.first(row, "NM_DOADOR_RFB", "NM_DOADOR", "NM_DOADOR_ORIGINARIO_RFB", "NM_DOADOR_ORIGINARIO")
            amount_value = cls.first(row, "VR_RECEITA")
            date_value = cls.first(row, "DT_RECEITA")
            description = cls.first(row, "DS_RECEITA", "DS_TIPO_RECEITA")
            launch_id = cls.first(row, "SQ_RECEITA")
        else:
            counterparty_document = cls.first(row, "NR_CPF_CNPJ_FORNECEDOR")
            counterparty_name = cls.first(row, "NM_FORNECEDOR_RFB", "NM_FORNECEDOR")
            amount_value = cls.first(
                row,
                "VR_DESPESA_CONTRATADA" if family == "despesas-contratadas" else "VR_PAGTO_DESPESA",
                "VR_DESPESA",
            )
            date_value = cls.first(row, "DT_DESPESA")
            description = cls.first(row, "DS_DESPESA", "DS_TIPO_DESPESA")
            launch_id = cls.first(row, "SQ_DESPESA", "SQ_PARCELAMENTO_DESPESA")

        if not candidate_id or not counterparty_name:
            return None
        cnpj = cls.normalize_cnpj(counterparty_document)
        amount = cls.normalize_amount(amount_value)
        transaction_date = cls.normalize_date(date_value)
        return {
            "ano": year,
            "familia": family,
            "sq_candidato": candidate_id,
            "nome_candidato": cls.first(row, "NM_CANDIDATO")[:300],
            "partido": cls.first(row, "SG_PARTIDO")[:40],
            "uf_candidato": cls.first(row, "SG_UF")[:2].upper(),
            "cargo_candidato": cls.first(row, "DS_CARGO")[:160],
            "tipo_contraparte": "PJ" if cnpj else ("PF" if counterparty_document else "NAO_IDENTIFICADO"),
            "nome_contraparte": counterparty_name[:300],
            "cnpj_contraparte": cnpj,
            "valor": amount,
            "data_lancamento": transaction_date,
            "descricao_lancamento": description[:500],
            "identificador_lancamento": launch_id[:120],
            "data_geracao": cls.first(row, "DT_GERACAO")[:30],
            "hora_geracao": cls.first(row, "HH_GERACAO")[:30],
        }

    @staticmethod
    def first(row, *keys):
        for key in keys:
            value = str(row.get(key) or "").strip()
            if value:
                return value
        return ""

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def normalize_amount(value):
        value = str(value or "").strip()
        if not value:
            return ""
        normalized = value.replace(".", "").replace(",", ".") if "," in value else value
        try:
            amount = Decimal(normalized)
        except InvalidOperation:
            return ""
        if not amount.is_finite():
            return ""
        return format(amount.quantize(Decimal("0.01")), "f")

    @staticmethod
    def normalize_date(value):
        value = str(value or "").strip()
        if not value:
            return ""
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%Y%m%d"):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                continue
        return ""

    def save_record(self, source, run, parsed, source_url, download_url, source_file, row_number):
        canonical = canonical_json_bytes(parsed)
        digest = hashlib.sha256(canonical).hexdigest()
        metadata = {
            "record": parsed,
            "connector": "TSE — Prestação de Contas Eleitorais",
            "connector_version": CONNECTOR_VERSION,
            "source_file": source_file,
            "row_number": row_number,
            "download_url": download_url,
            "license": "Creative Commons Attribution (CC BY), conforme conjunto do Portal de Dados Abertos do TSE.",
            "redactions": [
                "CPF de candidatos, doadores e fornecedores não armazenados.",
                "Dados de gênero e raça/cor não armazenados.",
                "Endereços, contatos e dados bancários não armazenados.",
                "Pessoas físicas não são consolidadas por nome.",
            ],
            "hash_scope": "JSON canônico dos campos eleitorais e financeiros minimizados selecionados pelo NEXO.",
        }
        with transaction.atomic():
            evidence, created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": (
                        f"TSE-PC-{parsed['familia']}-{parsed['ano']}-"
                        f"{parsed['sq_candidato']}-{digest[:16]}"
                    ),
                    "source_url": source_url,
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": metadata,
                },
            )
            archive_evidence_payload(evidence, canonical)
            self.create_campaign_relationship(evidence, parsed)
        return created

    def create_campaign_relationship(self, evidence, parsed):
        candidate = self.resolve_candidate(parsed, evidence)
        if candidate is None:
            return
        counterparty = self.resolve_counterparty(parsed, evidence)
        if counterparty is None or counterparty.pk == candidate.pk:
            return
        transaction_date = None
        if parsed["data_lancamento"]:
            transaction_date = datetime.strptime(parsed["data_lancamento"], "%Y-%m-%d").date()

        if parsed["familia"] == "receitas":
            source_entity, target_entity = counterparty, candidate
            relationship_type = "doou_para"
            movement = "receita declarada pela campanha"
        else:
            source_entity, target_entity = counterparty, candidate
            relationship_type = "forneceu_para_campanha"
            movement = "despesa contratada/paga pela campanha"

        description = (
            f"{movement}; valor declarado: R$ {parsed['valor'] or 'não informado'}; "
            f"lançamento: {parsed['data_lancamento'] or 'data não informada'}; "
            f"eleição: {parsed['ano']}."
        )
        relationship, _ = Relationship.objects.get_or_create(
            source_entity=source_entity,
            target_entity=target_entity,
            relationship_type=relationship_type,
            valid_from=transaction_date,
            defaults={
                "description": description,
                "status": Relationship.Status.OBSERVED,
            },
        )
        relationship.evidence.add(evidence)

    def resolve_candidate(self, parsed, evidence):
        identifier_value = f"{parsed['ano']}:{parsed['sq_candidato']}"
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.ELECTORAL,
                value=identifier_value,
                issuer="TSE",
                entity__entity_type=Entity.Type.PERSON,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            candidate = matches[0].entity
        else:
            candidate = Entity.objects.create(
                entity_type=Entity.Type.PERSON,
                name=parsed["nome_candidato"] or f"Candidato TSE {identifier_value}",
                description="Pessoa candidata identificada em registro oficial de prestação de contas eleitoral.",
            )
            EntityIdentifier.objects.create(
                entity=candidate,
                identifier_type=EntityIdentifier.Type.ELECTORAL,
                value=identifier_value,
                issuer="TSE",
                source_evidence=evidence,
            )
        candidate.source_evidence.add(evidence)
        return candidate

    def resolve_counterparty(self, parsed, evidence):
        cnpj = parsed["cnpj_contraparte"]
        if cnpj:
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.CNPJ,
                    value=cnpj,
                    entity__entity_type=Entity.Type.COMPANY,
                ).select_related("entity")[:2]
            )
            if len(matches) > 1:
                return None
            if matches:
                entity = matches[0].entity
            else:
                entity = Entity.objects.create(
                    entity_type=Entity.Type.COMPANY,
                    name=parsed["nome_contraparte"],
                    description="Pessoa jurídica identificada como contraparte em prestação de contas eleitoral do TSE.",
                )
                EntityIdentifier.objects.create(
                    entity=entity,
                    identifier_type=EntityIdentifier.Type.CNPJ,
                    value=cnpj,
                    issuer="TSE — Prestação de Contas",
                    source_evidence=evidence,
                )
        else:
            entity_type = (
                Entity.Type.PERSON
                if parsed["tipo_contraparte"] == "PF"
                else Entity.Type.OTHER
            )
            description = (
                "Pessoa física listada como contraparte em prestação de contas eleitoral; "
                "CPF foi descartado e identidade não é consolidada por nome."
                if entity_type == Entity.Type.PERSON
                else "Contraparte em prestação de contas eleitoral sem CNPJ público validado."
            )
            entity = Entity.objects.filter(
                entity_type=entity_type,
                name=parsed["nome_contraparte"],
                description=description,
                source_evidence=evidence,
            ).first()
            if entity is None:
                entity = Entity.objects.create(
                    entity_type=entity_type,
                    name=parsed["nome_contraparte"],
                    description=description,
                )
        entity.source_evidence.add(evidence)
        return entity
