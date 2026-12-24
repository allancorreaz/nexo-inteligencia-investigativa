import hashlib
import json
import re
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import (
    Alert,
    AnalysisRule,
    AnalysisRun,
    Entity,
    EntityIdentifier,
    Evidence,
    Relationship,
    Source,
)


SOURCE_NAME = "Portal Nacional de Contratações Públicas (PNCP)"
RULE_KEY = "pncp-fornecedor-multiplos-contratos-por-orgao"
RULE_VERSION = "1.0.0"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")


class Command(BaseCommand):
    help = (
        "Analisa a amostra PNCP armazenada e sinaliza fornecedores PJ com "
        "múltiplos contratos distintos para o mesmo órgão."
    )

    def add_arguments(self, parser):
        parser.add_argument("--minimo-contratos", type=int, default=3)
        parser.add_argument("--limite-registros", type=int, default=20000)

    def handle(self, *args, **options):
        minimum = options["minimo_contratos"]
        limit = options["limite_registros"]
        if minimum < 2 or minimum > 1000:
            raise CommandError("--minimo-contratos deve ficar entre 2 e 1000.")
        if limit < 1 or limit > 100000:
            raise CommandError("--limite-registros deve ficar entre 1 e 100000.")

        source = Source.objects.filter(name=SOURCE_NAME).first()
        if source is None:
            raise CommandError("Nenhuma fonte PNCP cadastrada. Execute uma coleta antes da análise.")

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Fornecedor com múltiplos contratos no mesmo órgão",
                "version": RULE_VERSION,
                "purpose": (
                    "Descrever concentração quantitativa de contratos publicados "
                    "para apoiar triagem documental, sem classificar a situação como irregular."
                ),
                "method": (
                    "Agrupar contratos PNCP distintos pelo CNPJ de fornecedor pessoa jurídica "
                    "e pelo CNPJ do órgão contratante; considerar somente o registro mais recente "
                    "coletado de cada número de controle PNCP."
                ),
                "limitations": (
                    "A análise cobre apenas as evidências PNCP armazenadas e limitadas pela execução. "
                    "Não mede participação de mercado, competição, qualidade, execução, pagamentos, "
                    "justificativas legais ou contexto econômico. A quantidade de contratos não "
                    "indica irregularidade ou favorecimento."
                ),
                "default_severity": AnalysisRule.Severity.INFO,
                "parameters": {"minimum_distinct_contracts": minimum},
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")

        run = AnalysisRun.objects.create(
            rule=rule,
            status=AnalysisRun.Status.RUNNING,
            parameters={
                "minimum_distinct_contracts": minimum,
                "max_evidence_records": limit,
                "source": SOURCE_NAME,
            },
            started_at=timezone.now(),
        )
        try:
            evidence_rows = list(
                Evidence.objects.filter(source=source)
                .order_by("-collected_at")[:limit]
            )
            latest_by_contract = {}
            for evidence in evidence_rows:
                record = (evidence.metadata.get("record") or evidence.metadata.get("summary", {}))
                if not isinstance(record, dict):
                    continue
                control = str(record.get("numeroControlePNCP") or evidence.external_id or evidence.id)
                latest_by_contract.setdefault(control, evidence)

            groups = defaultdict(list)
            supplier_names = {}
            agency_names = {}
            for evidence in latest_by_contract.values():
                record = (evidence.metadata.get("record") or evidence.metadata.get("summary", {}))
                if record.get("tipoPessoa") != "PJ":
                    continue
                supplier_cnpj = self.normalize_cnpj(record.get("niFornecedor"))
                agency = record.get("orgaoEntidade") or {}
                agency_cnpj = self.normalize_cnpj(agency.get("cnpj"))
                if not supplier_cnpj or not agency_cnpj:
                    continue
                key = (supplier_cnpj, agency_cnpj)
                groups[key].append(evidence)
                supplier_names[key] = str(record.get("nomeRazaoSocialFornecedor") or supplier_cnpj)
                agency_names[key] = str(agency.get("razaoSocial") or agency_cnpj)

            created_count = 0
            matched_groups = 0
            for (supplier_cnpj, agency_cnpj), evidences in groups.items():
                if len(evidences) < minimum:
                    continue
                matched_groups += 1
                supplier = self.resolve_entity(
                    Entity.Type.COMPANY, supplier_names[(supplier_cnpj, agency_cnpj)],
                    supplier_cnpj, evidences[0],
                )
                agency = self.resolve_entity(
                    Entity.Type.PUBLIC_BODY, agency_names[(supplier_cnpj, agency_cnpj)],
                    agency_cnpj, evidences[0],
                )
                if supplier is None or agency is None:
                    continue

                controls = sorted(
                    str((item.metadata.get("record") or item.metadata.get("summary", {})).get("numeroControlePNCP") or item.external_id)
                    for item in evidences
                )
                fingerprint_payload = {
                    "rule": rule.key,
                    "version": rule.version,
                    "supplier_cnpj": supplier_cnpj,
                    "agency_cnpj": agency_cnpj,
                    "contracts": controls,
                }
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()

                with transaction.atomic():
                    relationship, _ = Relationship.objects.get_or_create(
                        source_entity=supplier,
                        target_entity=agency,
                        relationship_type="contratado_por",
                        defaults={
                            "description": "Relação contratual observada em registros do PNCP.",
                            "status": Relationship.Status.OBSERVED,
                        },
                    )
                    relationship.evidence.add(*evidences)
                    alert, was_created = Alert.objects.get_or_create(
                        rule=rule,
                        fingerprint=fingerprint,
                        defaults={
                            "analysis_run": run,
                            "title": "Múltiplos contratos do mesmo fornecedor com o mesmo órgão",
                            "summary": (
                                f"Foram identificados {len(evidences)} contratos PNCP distintos "
                                f"do fornecedor {supplier.name} com o órgão {agency.name} "
                                f"na amostra armazenada."
                            ),
                            "rationale": (
                                f"A regra agrupou {len(evidences)} números de controle PNCP distintos "
                                "pelo CNPJ publicado do fornecedor pessoa jurídica e pelo CNPJ do órgão. "
                                "O resultado é descritivo e depende dos registros atualmente coletados."
                            ),
                            "limitations": rule.limitations,
                            "severity": AnalysisRule.Severity.INFO,
                        },
                    )
                    alert.entities.add(supplier, agency)
                    alert.relationships.add(relationship)
                    alert.evidence.add(*evidences)
                created_count += int(was_created)

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = len(evidence_rows)
            run.alerts_created = created_count
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "status", "records_examined", "alerts_created", "finished_at",
            ])
            self.stdout.write(self.style.SUCCESS(
                f"Análise concluída. Evidências examinadas: {len(evidence_rows)}; "
                f"grupos acima do limite: {matched_groups}; novos alertas: {created_count}."
            ))
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise de concentração PNCP: {exc}") from exc

    @staticmethod
    def normalize_cnpj(value):
        if value is None:
            return ""
        normalized = re.sub(r"[^A-Z0-9]", "", str(value).upper())
        return normalized if CNPJ_PATTERN.fullmatch(normalized) else ""

    @staticmethod
    def resolve_entity(entity_type, name, cnpj, evidence):
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.CNPJ,
                value=cnpj,
                entity__entity_type=entity_type,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(entity_type=entity_type, name=name)
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=EntityIdentifier.Type.CNPJ,
                value=cnpj,
                issuer="PNCP",
                source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity
