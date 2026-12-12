import csv
import hashlib
import io
import re
import zipfile
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload, canonical_json_bytes
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source


SOURCE_NAME = "Receita Federal — Dados Abertos CNPJ (QSA)"
SOURCE_URL = "https://www.gov.br/receitafederal/dados"
CONNECTOR_VERSION = "1.0.0"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")
CNPJ_BASE_PATTERN = re.compile(r"^[A-Z0-9]{8}$")


class Command(BaseCommand):
    help = (
        "Importa QSA da Receita Federal para CNPJs-base selecionados, descartando CPF "
        "e dados de representantes legais."
    )

    def add_arguments(self, parser):
        parser.add_argument("--arquivo", action="append", required=True, help="Arquivo ZIP Socios*.zip; pode ser repetido.")
        parser.add_argument("--cnpj-base", action="append", required=True, help="Raiz de 8 posições do CNPJ; pode ser repetida.")
        parser.add_argument("--competencia", required=True, help="Competência da base no formato AAAA-MM.")
        parser.add_argument("--source-url", default=SOURCE_URL, help="URL oficial de origem da competência/arquivo.")
        parser.add_argument("--max-registros", type=int, default=0, help="Máximo de linhas QSA correspondentes; 0 = sem limite.")

    def handle(self, *args, **options):
        if not re.fullmatch(r"\d{4}-\d{2}", options["competencia"]):
            raise CommandError("--competencia deve usar o formato AAAA-MM.")
        if options["max_registros"] < 0:
            raise CommandError("--max-registros não pode ser negativo.")

        bases = {self.normalize_cnpj_base(value) for value in options["cnpj_base"]}
        if not bases or "" in bases:
            raise CommandError("Informe ao menos um CNPJ-base válido com oito posições.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Secretaria Especial da Receita Federal do Brasil",
                "description": (
                    "Quadro de Sócios e Administradores do Cadastro Nacional da Pessoa Jurídica, "
                    "publicado no repositório de dados abertos da Receita Federal."
                ),
                "base_url": SOURCE_URL,
                "access_method": "bulk_download",
                "expected_frequency": "Mensal, conforme publicação da Receita Federal.",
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
            for archive_path in options["arquivo"]:
                path = Path(archive_path).expanduser()
                if not path.is_file():
                    raise CommandError(f"Arquivo não encontrado: {path}")
                with zipfile.ZipFile(path) as archive:
                    member = self.find_data_member(archive)
                    with archive.open(member, "r") as binary_stream:
                        text_stream = io.TextIOWrapper(binary_stream, encoding="latin-1", newline="")
                        reader = csv.reader(text_stream, delimiter=";", quotechar='"')
                        for row_number, row in enumerate(reader, start=1):
                            rows_seen += 1
                            parsed = self.parse_row(row)
                            if parsed is None:
                                malformed += 1
                                continue
                            if parsed["cnpj_basico"] not in bases:
                                continue
                            rows_matched += 1
                            evidence_created += int(self.save_record(
                                source=source,
                                run=run,
                                parsed=parsed,
                                source_url=options["source_url"],
                                source_file=path.name,
                                row_number=row_number,
                                competence=options["competencia"],
                            ))
                            if options["max_registros"] and rows_matched >= options["max_registros"]:
                                break
                    if options["max_registros"] and rows_matched >= options["max_registros"]:
                        break

            run.records_seen = rows_matched
            run.records_created = evidence_created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.error_summary = f"Linhas lidas: {rows_seen}; linhas inválidas: {malformed}."
            run.save(update_fields=[
                "records_seen", "records_created", "status", "finished_at", "error_summary",
            ])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"QSA RFB concluído. Linhas lidas: {rows_seen}; correspondentes: {rows_matched}; "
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
            raise CommandError(f"Falha na importação QSA da Receita Federal: {exc}") from exc

    @staticmethod
    def find_data_member(archive):
        candidates = [
            name for name in archive.namelist()
            if not name.endswith("/") and ("SOCIO" in name.upper() or name.lower().endswith(".csv"))
        ]
        if len(candidates) != 1:
            raise CommandError(
                "O ZIP deve conter exatamente um arquivo de dados de sócios (SOCIO/CSV)."
            )
        return candidates[0]

    @classmethod
    def parse_row(cls, row):
        if len(row) < 11:
            return None
        base = cls.normalize_cnpj_base(row[0])
        partner_type = str(row[1] or "").strip()
        partner_name = str(row[2] or "").strip()
        if not base or partner_type not in {"1", "2", "3"} or not partner_name:
            return None

        parsed = {
            "cnpj_basico": base,
            "tipo_socio": {"1": "PJ", "2": "PF", "3": "ESTRANGEIRO"}[partner_type],
            "nome_socio": partner_name[:300],
            "qualificacao_socio": str(row[4] or "").strip(),
            "data_entrada_sociedade": cls.normalize_date(row[5]),
            "pais": str(row[6] or "").strip() if partner_type == "3" else "",
            # CPF de PF, CPF de representante, nome de representante e faixa etária
            # são deliberadamente descartados.
            "cnpj_socio": "",
        }
        if partner_type == "1":
            partner_cnpj = cls.normalize_cnpj(row[3])
            if not partner_cnpj:
                # O layout pode fornecer somente o CNPJ-base do sócio PJ.
                partner_base = cls.normalize_cnpj_base(row[3])
                if not partner_base:
                    return None
                parsed["cnpj_socio"] = partner_base
                parsed["cnpj_socio_tipo"] = "BASE"
            else:
                parsed["cnpj_socio"] = partner_cnpj
                parsed["cnpj_socio_tipo"] = "COMPLETO"
        return parsed

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def normalize_cnpj_base(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if CNPJ_BASE_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def normalize_date(value):
        value = str(value or "").strip()
        if not value or value == "00000000" or not re.fullmatch(r"\d{8}", value):
            return ""
        try:
            return datetime.strptime(value, "%Y%m%d").date().isoformat()
        except ValueError:
            return ""

    def save_record(self, source, run, parsed, source_url, source_file, row_number, competence):
        archived_record = {**parsed, "competencia": competence}
        canonical = canonical_json_bytes(archived_record)
        digest = hashlib.sha256(canonical).hexdigest()
        metadata = {
            "record": archived_record,
            "connector": "Receita Federal — Dados Abertos CNPJ (QSA)",
            "connector_version": CONNECTOR_VERSION,
            "competencia": competence,
            "source_file": source_file,
            "row_number": row_number,
            "license": "Dados Abertos da Receita Federal; consulte termos e atribuição da fonte.",
            "redactions": [
                "CPF de sócio pessoa física não armazenado.",
                "CPF de representante legal não armazenado.",
                "Nome de representante legal não armazenado.",
                "Faixa etária não armazenada.",
                "Percentual de participação não coletado.",
            ],
            "hash_scope": "JSON canônico dos campos QSA minimizados e selecionados pelo NEXO.",
        }
        with transaction.atomic():
            evidence, created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": f"RFB-QSA-{parsed['cnpj_basico']}-{digest[:20]}",
                    "source_url": source_url,
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": metadata,
                },
            )
            archive_evidence_payload(evidence, canonical)
            self.create_shareholder_relationship(evidence, parsed, competence)
        return created

    def create_shareholder_relationship(self, evidence, parsed, competence):
        company = self.resolve_company_root(
            parsed["cnpj_basico"], evidence,
        )
        if company is None:
            return

        partner_type = parsed["tipo_socio"]
        partner = None
        if partner_type == "PF":
            partner = Entity.objects.filter(
                entity_type=Entity.Type.PERSON,
                source_evidence=evidence,
            ).first()
            if partner is None:
                partner = Entity.objects.create(
                    entity_type=Entity.Type.PERSON,
                    name=parsed["nome_socio"],
                    description=(
                        "Pessoa listada como sócia em registro público do QSA da Receita Federal. "
                        "Identidade não consolidada: CPF foi deliberadamente descartado e nome não é "
                        "usado como identificador único."
                    ),
                )
            partner.source_evidence.add(evidence)
        elif partner_type == "PJ":
            partner_cnpj = parsed["cnpj_socio"]
            if parsed.get("cnpj_socio_tipo") == "BASE":
                partner = self.resolve_company_root(partner_cnpj, evidence, parsed["nome_socio"])
            else:
                partner_base = partner_cnpj[:8]
                partner = self.resolve_company_root(partner_base, evidence, parsed["nome_socio"])
                self.resolve_company_branch(partner_cnpj, parsed["nome_socio"], partner, evidence)
        else:
            partner = Entity.objects.filter(
                entity_type=Entity.Type.OTHER,
                source_evidence=evidence,
            ).first()
            if partner is None:
                partner = Entity.objects.create(
                    entity_type=Entity.Type.OTHER,
                    name=parsed["nome_socio"],
                    description="Sócio estrangeiro listado no QSA; tipo de pessoa não inferido.",
                )
            partner.source_evidence.add(evidence)

        if partner is None or partner.pk == company.pk:
            return
        entry_date = None
        if parsed["data_entrada_sociedade"]:
            entry_date = datetime.strptime(parsed["data_entrada_sociedade"], "%Y-%m-%d").date()
        relationship, _ = Relationship.objects.get_or_create(
            source_entity=partner,
            target_entity=company,
            relationship_type="socio_de",
            valid_from=entry_date,
            defaults={
                "description": (
                    f"QSA da Receita Federal indica participação como sócio; "
                    f"qualificação {parsed['qualificacao_socio'] or 'não informada'}; "
                    f"competência {competence}. O registro não confirma vigência atual."
                ),
                "status": Relationship.Status.OBSERVED,
            },
        )
        relationship.evidence.add(evidence)

    def resolve_company_root(self, cnpj_base, evidence, name=None):
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                issuer="Receita Federal — CNPJ Base",
                value=cnpj_base,
                entity__entity_type=Entity.Type.COMPANY,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            company = matches[0].entity
        else:
            existing_branch = EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.CNPJ,
                value__startswith=cnpj_base,
                entity__entity_type=Entity.Type.COMPANY,
            ).select_related("entity").first()
            inferred_name = name or (existing_branch.entity.name if existing_branch else None)
            company = Entity.objects.create(
                entity_type=Entity.Type.COMPANY,
                name=str(inferred_name or f"Empresa — CNPJ base {cnpj_base}")[:300],
                description=(
                    "Entidade raiz de pessoa jurídica identificada pelo CNPJ-base de oito posições "
                    "na base pública QSA da Receita Federal."
                ),
            )
            EntityIdentifier.objects.create(
                entity=company,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=cnpj_base,
                issuer="Receita Federal — CNPJ Base",
                source_evidence=evidence,
            )
        company.source_evidence.add(evidence)

        branches = EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.CNPJ,
            value__startswith=cnpj_base,
            entity__entity_type=Entity.Type.COMPANY,
        ).select_related("entity")
        for identifier in branches:
            branch = identifier.entity
            if branch.pk == company.pk:
                continue
            relation, _ = Relationship.objects.get_or_create(
                source_entity=branch,
                target_entity=company,
                relationship_type="estabelecimento_de",
                defaults={
                    "description": "Estabelecimento associado ao mesmo CNPJ-base publicado pela Receita Federal.",
                    "status": Relationship.Status.OBSERVED,
                },
            )
            relation.evidence.add(evidence)
            branch.source_evidence.add(evidence)
        return company

    def resolve_company_branch(self, cnpj, name, root, evidence):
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
            branch = matches[0].entity
        else:
            branch = Entity.objects.create(
                entity_type=Entity.Type.COMPANY,
                name=str(name or cnpj)[:300],
                description="Pessoa jurídica listada como sócia em registro QSA da Receita Federal.",
            )
            EntityIdentifier.objects.create(
                entity=branch,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value=cnpj,
                issuer="Receita Federal — QSA",
                source_evidence=evidence,
            )
        branch.source_evidence.add(evidence)
        if root and branch.pk != root.pk:
            relation, _ = Relationship.objects.get_or_create(
                source_entity=branch,
                target_entity=root,
                relationship_type="estabelecimento_de",
                defaults={
                    "description": "Estabelecimento associado ao CNPJ-base da pessoa jurídica sócia.",
                    "status": Relationship.Status.OBSERVED,
                },
            )
            relation.evidence.add(evidence)
        return branch
