import hashlib
import json
from collections import defaultdict, deque

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import (
    Alert,
    AnalysisRule,
    AnalysisRun,
    Entity,
    Evidence,
    Relationship,
)


RULE_KEY = "qsa-rede-societaria-fornecedores-pncp"
RULE_VERSION = "1.0.0"
OWNERSHIP_TYPES = ("socio_de", "estabelecimento_de")
VALID_STATUSES = (Relationship.Status.OBSERVED, Relationship.Status.REVIEWED)


class Command(BaseCommand):
    help = (
        "Identifica componentes de relações societárias observadas que conectam "
        "duas ou mais empresas fornecedoras registradas no PNCP."
    )

    def add_arguments(self, parser):
        parser.add_argument("--minimo-fornecedores", type=int, default=2)
        parser.add_argument("--limite-relacoes", type=int, default=50000)

    def handle(self, *args, **options):
        minimum = options["minimo_fornecedores"]
        limit = options["limite_relacoes"]
        if not 2 <= minimum <= 100:
            raise CommandError("--minimo-fornecedores deve ficar entre 2 e 100.")
        if not 1 <= limit <= 200000:
            raise CommandError("--limite-relacoes deve ficar entre 1 e 200000.")

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Rede societária observada entre fornecedores públicos",
                "version": RULE_VERSION,
                "purpose": (
                    "Mapear empresas fornecedoras conectadas por relações societárias ou de "
                    "estabelecimento publicadas no QSA da Receita Federal."
                ),
                "method": (
                    "Construir componentes conectados usando relações QSA socio_de e "
                    "estabelecimento_de sustentadas por evidências; identificar nesses componentes "
                    "duas ou mais empresas com relações fornecedor_em para contratos PNCP."
                ),
                "limitations": (
                    "QSA não informa percentual de participação nem comprova controle societário, "
                    "beneficiário final ou vigência atual. Relações podem ser indiretas e snapshots "
                    "podem estar desatualizados. A presença de empresas relacionadas em contratos "
                    "públicos não indica irregularidade, favorecimento ou conluio."
                ),
                "default_severity": AnalysisRule.Severity.INFO,
                "parameters": {"minimum_supplier_companies": minimum, "max_relationships": limit},
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")

        run = AnalysisRun.objects.create(
            rule=rule,
            status=AnalysisRun.Status.RUNNING,
            parameters={
                "minimum_supplier_companies": minimum,
                "max_relationships": limit,
            },
            started_at=timezone.now(),
        )
        try:
            ownership_edges = list(
                Relationship.objects.filter(
                    relationship_type__in=OWNERSHIP_TYPES,
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.COMPANY,
                    target_entity__entity_type=Entity.Type.COMPANY,
                ).distinct().select_related(
                    "source_entity", "target_entity",
                ).prefetch_related(
                    "evidence",
                ).order_by("created_at")[:limit]
            )
            supplier_edges = list(
                Relationship.objects.filter(
                    relationship_type="fornecedor_em",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.COMPANY,
                    target_entity__entity_type=Entity.Type.CONTRACT,
                ).distinct().select_related(
                    "source_entity", "target_entity",
                ).prefetch_related(
                    "evidence",
                ).order_by("created_at")[:limit]
            )
            agency_edges = list(
                Relationship.objects.filter(
                    relationship_type="orgao_contratante_de",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.PUBLIC_BODY,
                    target_entity__entity_type=Entity.Type.CONTRACT,
                ).distinct().select_related(
                    "source_entity", "target_entity",
                ).prefetch_related(
                    "evidence",
                ).order_by("created_at")[:limit]
            )

            adjacency = defaultdict(set)
            edges_by_node = defaultdict(list)
            for edge in ownership_edges:
                source_id = edge.source_entity_id
                target_id = edge.target_entity_id
                adjacency[source_id].add(target_id)
                adjacency[target_id].add(source_id)
                edges_by_node[source_id].append(edge)
                edges_by_node[target_id].append(edge)

            suppliers_by_node = defaultdict(list)
            for edge in supplier_edges:
                suppliers_by_node[edge.source_entity_id].append(edge)

            agencies_by_contract = defaultdict(list)
            for edge in agency_edges:
                agencies_by_contract[edge.target_entity_id].append(edge)

            visited = set()
            groups_found = alerts_created = 0
            for start_node in adjacency:
                if start_node in visited:
                    continue
                component = set()
                queue = deque([start_node])
                visited.add(start_node)
                while queue:
                    node = queue.popleft()
                    component.add(node)
                    for neighbor in adjacency[node]:
                        if neighbor not in visited:
                            visited.add(neighbor)
                            queue.append(neighbor)

                component_suppliers = [
                    edge for company_id in component
                    for edge in suppliers_by_node.get(company_id, [])
                ]
                supplier_ids = {edge.source_entity_id for edge in component_suppliers}
                if len(supplier_ids) < minimum:
                    continue
                groups_found += 1

                group_ownership_edges = {
                    edge.pk: edge
                    for node in component
                    for edge in edges_by_node.get(node, [])
                    if edge.source_entity_id in component and edge.target_entity_id in component
                }
                contract_ids = {edge.target_entity_id for edge in component_suppliers}
                group_agency_edges = {
                    edge.pk: edge
                    for contract_id in contract_ids
                    for edge in agencies_by_contract.get(contract_id, [])
                }
                company_entities = list(
                    Entity.objects.filter(pk__in=component).order_by("name")
                )
                supplier_entities = list(
                    Entity.objects.filter(pk__in=supplier_ids).order_by("name")
                )
                contract_entities = list(
                    Entity.objects.filter(pk__in=contract_ids).order_by("name")
                )
                agency_ids = {edge.source_entity_id for edge in group_agency_edges.values()}
                agency_entities = list(Entity.objects.filter(pk__in=agency_ids).order_by("name"))

                all_relationships = (
                    list(group_ownership_edges.values())
                    + component_suppliers
                    + list(group_agency_edges.values())
                )
                all_evidence = {
                    evidence.pk: evidence
                    for relationship in all_relationships
                    for evidence in relationship.evidence.all()
                }
                if not all_evidence:
                    continue

                fingerprint_payload = {
                    "rule": rule.key,
                    "version": rule.version,
                    "companies": sorted(str(entity.pk) for entity in company_entities),
                    "suppliers": sorted(str(entity.pk) for entity in supplier_entities),
                    "contracts": sorted(str(entity.pk) for entity in contract_entities),
                    "relationships": sorted(str(item.pk) for item in all_relationships),
                }
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                supplier_names = ", ".join(entity.name for entity in supplier_entities[:8])
                agency_names = ", ".join(entity.name for entity in agency_entities[:8]) or "órgãos não identificados"
                with transaction.atomic():
                    alert, was_created = Alert.objects.get_or_create(
                        rule=rule,
                        fingerprint=fingerprint,
                        defaults={
                            "analysis_run": run,
                            "title": "Empresas fornecedoras conectadas por relações societárias observadas",
                            "summary": (
                                f"Foram identificadas {len(supplier_entities)} empresas fornecedoras "
                                f"conectadas por registros QSA/estabelecimento em um componente com "
                                f"{len(company_entities)} empresas e {len(contract_entities)} contratos PNCP."
                            ),
                            "rationale": (
                                f"Fornecedores observados: {supplier_names}. Órgãos associados aos contratos: "
                                f"{agency_names}. As conexões foram construídas exclusivamente a partir de "
                                "relações QSA e de estabelecimento vinculadas a evidências, além de contratos PNCP."
                            ),
                            "limitations": rule.limitations,
                            "severity": AnalysisRule.Severity.INFO,
                        },
                    )
                    alert.entities.add(
                        *company_entities,
                        *contract_entities,
                        *agency_entities,
                    )
                    alert.relationships.add(*all_relationships)
                    alert.evidence.add(*all_evidence.values())
                alerts_created += int(was_created)

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = len(ownership_edges) + len(supplier_edges) + len(agency_edges)
            run.alerts_created = alerts_created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise societária concluída. Relações examinadas: {run.records_examined}; "
                f"redes com fornecedores conectados: {groups_found}; novos alertas: {alerts_created}."
            ))
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise da rede societária: {exc}") from exc
