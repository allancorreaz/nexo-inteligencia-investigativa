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
RULE_KEY = "pncp-fornecedor-multiplos-orgaos"
RULE_VERSION = "1.0.0"
CNPJ_PATTERN = re.compile(r"^[A-Z0-9]{12}[0-9]{2}$")


class Command(BaseCommand):
    help = (
        "Identifica fornecedores PJ com contratos publicados em múltiplos órgãos; "
        "resultado descritivo, não indicativo de irregularidade."
    )

    def add_arguments(self, parser):
        parser.add_argument("--minimo-orgaos", type=int, default=2)
        parser.add_argument("--limite-registros", type=int, default=50000)

    def handle(self, *args, **options):
        minimum = options["minimo_orgaos"]
        limit = options["limite_registros"]
        if not 2 <= minimum <= 1000:
            raise CommandError("--minimo-orgaos deve ficar entre 2 e 1000.")
        if not 1 <= limit <= 200000:
            raise CommandError("--limite-registros deve ficar entre 1 e 200000.")

        source = Source.objects.filter(name=SOURCE_NAME).first()
        if source is None:
            raise CommandError("Fonte PNCP não cadastrada. Execute uma coleta antes da análise.")

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Fornecedor com contratos em múltiplos órgãos",
                "version": RULE_VERSION,
                "purpose": (
                    "Descrever a distribuição de contratos publicados por fornecedor pessoa jurídica "
                    "entre órgãos contratantes, para orientar pesquisa documental."
                ),
                "method": (
                    "Deduplicar pelo número de controle PNCP e agrupar registros por CNPJ do fornecedor; "
                    "contar órgãos distintos pelo CNPJ publicado do órgão contratante."
                ),
                "limitations": (
                    "A análise cobre somente os registros PNCP armazenados no NEXO e limitados pela execução. "
                    "Não mede participação de mercado, competição, preços, execução, pagamentos, justificativas "
                    "legais ou concentração econômica. Atuar em múltiplos órgãos é atividade possível e lícita; "
                    "o resultado não indica favorecimento ou irregularidade."
                ),
                "default_severity": AnalysisRule.Severity.INFO,
                "parameters": {"minimum_distinct_agencies": minimum},
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")

        run = AnalysisRun.objects.create(
            rule=rule,
            status=AnalysisRun.Status.RUNNING,
            parameters={
                "minimum_distinct_agencies": minimum,
                "max_evidence_records": limit,
                "source": SOURCE_NAME,
            },
            started_at=timezone.now(),
        )
        try:
            evidence_rows = list(
                Evidence.objects.filter(source=source).order_by("-collected_at")[:limit]
            )
            latest_by_contract = {}
            for evidence in evidence_rows:
                record = (evidence.metadata.get("record") or evidence.metadata.get("summary", {}))
                if not isinstance(record, dict):
                    continue
                control = str(record.get("numeroControlePNCP") or evidence.external_id or evidence.pk)
                latest_by_contract.setdefault(control, evidence)

            suppliers = defaultdict(lambda: {"name": "", "agencies": defaultdict(list)})
            for evidence in latest_by_contract.values():
                record = (evidence.metadata.get("record") or evidence.metadata.get("summary", {}))
                if str(record.get("tipoPessoa") or "").upper() != "PJ":
                    continue
                supplier_cnpj = self.normalize_cnpj(record.get("niFornecedor"))
                agency_data = record.get("orgaoEntidade") or {}
                if not isinstance(agency_data, dict):
                    continue
                agency_cnpj = self.normalize_cnpj(agency_data.get("cnpj"))
                if not supplier_cnpj or not agency_cnpj:
                    continue
                group = suppliers[supplier_cnpj]
                group["name"] = str(record.get("nomeRazaoSocialFornecedor") or supplier_cnpj)
                group["agencies"][agency_cnpj].append(evidence)

            alerts_created = groups_found = 0
            for supplier_cnpj, data in suppliers.items():
                if len(data["agencies"]) < minimum:
                    continue
                groups_found += 1
                all_evidence = []
                supplier_evidence = next(iter(data["agencies"].values()))[0]
                supplier = self.resolve_entity(
                    Entity.Type.COMPANY, data["name"], supplier_cnpj, supplier_evidence,
                )
                if supplier is None:
                    continue
                agencies = []
                relationships = []
                agency_names = {}
                for agency_cnpj, agency_evidence in data["agencies"].items():
                    first_record = (agency_evidence[0].metadata.get("record") or agency_evidence[0].metadata.get("summary", {}))
                    agency_name = str(
                        (first_record.get("orgaoEntidade") or {}).get("razaoSocial")
                        or agency_cnpj
                    )
                    agency_names[agency_cnpj] = agency_name
                    agency = self.resolve_entity(
                        Entity.Type.PUBLIC_BODY, agency_name, agency_cnpj, agency_evidence[0],
                    )
                    if agency is None:
                        continue
                    agencies.append(agency)
                    all_evidence.extend(agency_evidence)
                    relationship, _ = Relationship.objects.get_or_create(
                        source_entity=supplier,
                        target_entity=agency,
                        relationship_type="contratado_por",
                        defaults={
                            "description": "Relação contratual observada em registros do PNCP.",
                            "status": Relationship.Status.OBSERVED,
                        },
                    )
                    relationship.evidence.add(*agency_evidence)
                    relationships.append(relationship)

                if len(agencies) < minimum:
                    continue
                controls = sorted({
                    str((item.metadata.get("record") or item.metadata.get("summary", {})).get("numeroControlePNCP") or item.external_id)
                    for item in all_evidence
                })
                fingerprint_payload = {
                    "rule": rule.key,
                    "version": rule.version,
                    "supplier_cnpj": supplier_cnpj,
                    "agencies": sorted(agency_names),
                    "contracts": controls,
                }
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                with transaction.atomic():
                    alert, was_created = Alert.objects.get_or_create(
                        rule=rule,
                        fingerprint=fingerprint,
                        defaults={
                            "analysis_run": run,
                            "title": "Fornecedor com contratos publicados em múltiplos órgãos",
                            "summary": (
                                f"Foram encontrados {len(controls)} contratos distintos do fornecedor "
                                f"{supplier.name} em {len(agencies)} órgãos diferentes na amostra armazenada."
                            ),
                            "rationale": (
                                "A regra agrupou números de controle PNCP distintos pelo CNPJ publicado "
                                "do fornecedor pessoa jurídica e contou CNPJs distintos de órgãos contratantes."
                            ),
                            "limitations": rule.limitations,
                            "severity": AnalysisRule.Severity.INFO,
                        },
                    )
                    alert.entities.add(supplier, *agencies)
                    alert.relationships.add(*relationships)
                    alert.evidence.add(*all_evidence)
                alerts_created += int(was_created)

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = len(evidence_rows)
            run.alerts_created = alerts_created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise concluída. Evidências examinadas: {len(evidence_rows)}; "
                f"fornecedores em múltiplos órgãos: {groups_found}; novos alertas: {alerts_created}."
            ))
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise de rede de fornecedores PNCP: {exc}") from exc

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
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
