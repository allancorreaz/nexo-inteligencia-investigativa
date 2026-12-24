import hashlib
import json
from collections import defaultdict, deque

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Alert, AnalysisRule, AnalysisRun, Entity, Relationship


RULE_KEY = "camara-cota-parlamentar-fornecedor-pncp"
RULE_VERSION = "1.0.0"
OWNERSHIP_TYPES = ("socio_de", "estabelecimento_de")
VALID_STATUSES = (Relationship.Status.OBSERVED, Relationship.Status.REVIEWED)


class Command(BaseCommand):
    help = (
        "Cruza empresas fornecedoras registradas em despesas da Cota Parlamentar "
        "com empresas fornecedoras em contratos PNCP."
    )

    def add_arguments(self, parser):
        parser.add_argument("--ano", type=int)
        parser.add_argument("--minimo-despesas", type=int, default=1)
        parser.add_argument("--minimo-contratos", type=int, default=1)
        parser.add_argument("--limite-relacoes", type=int, default=50000)

    def handle(self, *args, **options):
        expense_min = options["minimo_despesas"]
        contract_min = options["minimo_contratos"]
        limit = options["limite_relacoes"]
        if not 1 <= expense_min <= 1000 or not 1 <= contract_min <= 1000:
            raise CommandError("Os mínimos de despesas e contratos devem ficar entre 1 e 1000.")
        if not 1 <= limit <= 200000:
            raise CommandError("--limite-relacoes deve ficar entre 1 e 200000.")

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Fornecedor da Cota Parlamentar também aparece em contratos públicos",
                "version": RULE_VERSION,
                "purpose": (
                    "Relacionar empresas fornecedoras em despesas da Cota Parlamentar da Câmara "
                    "com fornecedores de contratos PNCP, por CNPJ e relações societárias documentadas."
                ),
                "method": (
                    "Construir componentes empresariais por relações QSA socio_de e estabelecimento_de; "
                    "identificar componentes com relações despesa_parlamentar_com de deputados e "
                    "fornecedor_em para contratos PNCP, sempre sustentadas por evidências."
                ),
                "limitations": (
                    "Uma despesa da Cota Parlamentar e um contrato público são relações documentais distintas. "
                    "A coincidência não demonstra irregularidade, conflito de interesses, favorecimento ou "
                    "contrapartida. A regra não avalia temporalidade causal, execução, pagamentos, legalidade "
                    "da despesa ou do contrato. Verifique documentos e normas aplicáveis."
                ),
                "default_severity": AnalysisRule.Severity.INFO,
                "parameters": {
                    "minimum_parliamentary_expenses": expense_min,
                    "minimum_public_contracts": contract_min,
                    "max_relationships": limit,
                },
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")

        run = AnalysisRun.objects.create(
            rule=rule,
            status=AnalysisRun.Status.RUNNING,
            parameters={
                "minimum_parliamentary_expenses": expense_min,
                "minimum_public_contracts": contract_min,
                "max_relationships": limit,
                "year": options.get("ano"),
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
                ).distinct().select_related("source_entity", "target_entity").prefetch_related("evidence")[:limit]
            )
            expense_edges = list(
                Relationship.objects.filter(
                    relationship_type="despesa_parlamentar_com",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.PERSON,
                    target_entity__entity_type=Entity.Type.COMPANY,
                ).distinct().select_related("source_entity", "target_entity").prefetch_related("evidence")[:limit]
            )
            supplier_edges = list(
                Relationship.objects.filter(
                    relationship_type="fornecedor_em",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.COMPANY,
                    target_entity__entity_type=Entity.Type.CONTRACT,
                ).distinct().select_related("source_entity", "target_entity").prefetch_related("evidence")[:limit]
            )
            agency_edges = list(
                Relationship.objects.filter(
                    relationship_type="orgao_contratante_de",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.PUBLIC_BODY,
                    target_entity__entity_type=Entity.Type.CONTRACT,
                ).distinct().select_related("source_entity", "target_entity").prefetch_related("evidence")[:limit]
            )

            year = options.get("ano")
            if year:
                expense_edges = [
                    edge for edge in expense_edges
                    if any(
                        str((item.metadata.get("record") or item.metadata.get("summary", {})).get("ano") or (item.metadata.get("record") or item.metadata.get("summary", {})).get("numAno")) == str(year)
                        for item in edge.evidence.all()
                    )
                ]

            adjacency = defaultdict(set)
            edges_by_node = defaultdict(list)
            company_ids = set()
            for edge in ownership_edges:
                left, right = edge.source_entity_id, edge.target_entity_id
                adjacency[left].add(right)
                adjacency[right].add(left)
                edges_by_node[left].append(edge)
                edges_by_node[right].append(edge)
                company_ids.update((left, right))
            expenses_by_company = defaultdict(list)
            for edge in expense_edges:
                company_id = edge.target_entity_id
                adjacency[company_id]
                company_ids.add(company_id)
                expenses_by_company[company_id].append(edge)
            suppliers_by_company = defaultdict(list)
            for edge in supplier_edges:
                company_id = edge.source_entity_id
                adjacency[company_id]
                company_ids.add(company_id)
                suppliers_by_company[company_id].append(edge)
            agencies_by_contract = defaultdict(list)
            for edge in agency_edges:
                agencies_by_contract[edge.target_entity_id].append(edge)

            visited = set()
            groups_found = alerts_created = 0
            for start_node in company_ids:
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

                group_expenses = [
                    edge for company_id in component
                    for edge in expenses_by_company.get(company_id, [])
                ]
                group_suppliers = [
                    edge for company_id in component
                    for edge in suppliers_by_company.get(company_id, [])
                ]
                if len(group_expenses) < expense_min or len(group_suppliers) < contract_min:
                    continue
                groups_found += 1

                deputies = list({
                    edge.source_entity_id: edge.source_entity
                    for edge in group_expenses
                }.values())
                contract_ids = {edge.target_entity_id for edge in group_suppliers}
                group_agency_edges = {
                    edge.pk: edge
                    for contract_id in contract_ids
                    for edge in agencies_by_contract.get(contract_id, [])
                }
                companies = list(Entity.objects.filter(pk__in=component).order_by("name"))
                contracts = list(Entity.objects.filter(pk__in=contract_ids).order_by("name"))
                agencies = list(Entity.objects.filter(
                    pk__in={edge.source_entity_id for edge in group_agency_edges.values()}
                ).order_by("name"))
                group_ownership_edges = {
                    edge.pk: edge
                    for node in component
                    for edge in edges_by_node.get(node, [])
                    if edge.source_entity_id in component and edge.target_entity_id in component
                }
                all_relationships = (
                    list(group_ownership_edges.values())
                    + group_expenses
                    + group_suppliers
                    + list(group_agency_edges.values())
                )
                all_evidence = {
                    item.pk: item
                    for relation in all_relationships
                    for item in relation.evidence.all()
                }
                if not all_evidence:
                    continue

                fingerprint_payload = {
                    "rule": rule.key,
                    "version": rule.version,
                    "companies": sorted(str(item.pk) for item in companies),
                    "deputies": sorted(str(item.pk) for item in deputies),
                    "contracts": sorted(str(item.pk) for item in contracts),
                    "relationships": sorted(str(item.pk) for item in all_relationships),
                }
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                company_names = ", ".join(item.name for item in companies[:8])
                deputy_names = ", ".join(item.name for item in deputies[:8])
                agency_names = ", ".join(item.name for item in agencies[:8]) or "órgãos não identificados"
                with transaction.atomic():
                    alert, was_created = Alert.objects.get_or_create(
                        rule=rule,
                        fingerprint=fingerprint,
                        defaults={
                            "analysis_run": run,
                            "title": "Fornecedor da Cota Parlamentar também aparece em contratos públicos",
                            "summary": (
                                f"O componente reúne {len(companies)} empresas, {len(group_expenses)} "
                                f"relações de despesas parlamentares com {len(deputies)} deputados e "
                                f"{len(contracts)} contratos PNCP."
                            ),
                            "rationale": (
                                f"Empresas conectadas: {company_names}. Parlamentares associados às despesas: "
                                f"{deputy_names}. Órgãos dos contratos PNCP: {agency_names}. "
                                "A conexão utiliza CNPJ e relações societárias/estabelecimento documentadas."
                            ),
                            "limitations": rule.limitations,
                            "severity": AnalysisRule.Severity.INFO,
                        },
                    )
                    alert.entities.add(*companies, *deputies, *contracts, *agencies)
                    alert.relationships.add(*all_relationships)
                    alert.evidence.add(*all_evidence.values())
                alerts_created += int(was_created)

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = (
                len(ownership_edges) + len(expense_edges) + len(supplier_edges) + len(agency_edges)
            )
            run.alerts_created = alerts_created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise Cota/PNCP concluída. Relações examinadas: {run.records_examined}; "
                f"componentes conectados: {groups_found}; novos alertas: {alerts_created}."
            ))
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise Cota Parlamentar/PNCP: {exc}") from exc
