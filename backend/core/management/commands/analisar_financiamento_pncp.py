import hashlib
import json
from collections import defaultdict, deque

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Alert, AnalysisRule, AnalysisRun, Entity, Relationship


RULE_KEY = "tse-financiamento-campanha-fornecedor-pncp"
RULE_VERSION = "1.0.0"
VALID_STATUSES = (Relationship.Status.OBSERVED, Relationship.Status.REVIEWED)
OWNERSHIP_TYPES = ("socio_de", "estabelecimento_de")


class Command(BaseCommand):
    help = (
        "Identifica empresas/grupos documentados que aparecem como doadores de campanha "
        "e fornecedores em contratos PNCP."
    )

    def add_arguments(self, parser):
        parser.add_argument("--ano-eleitoral", type=int)
        parser.add_argument("--minimo-movimentacoes", "--minimo-doacoes", dest="minimo_movimentacoes", type=int, default=1)
        parser.add_argument("--minimo-contratos", type=int, default=1)
        parser.add_argument("--limite-relacoes", type=int, default=50000)

    def handle(self, *args, **options):
        movement_min = options["minimo_movimentacoes"]
        contract_min = options["minimo_contratos"]
        limit = options["limite_relacoes"]
        if not 1 <= movement_min <= 1000 or not 1 <= contract_min <= 1000:
            raise CommandError("Os mínimos de movimentações de campanha e contratos devem ficar entre 1 e 1000.")
        if not 1 <= limit <= 200000:
            raise CommandError("--limite-relacoes deve ficar entre 1 e 200000.")

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Empresa com movimentação de campanha também aparece como fornecedora pública",
                "version": RULE_VERSION,
                "purpose": (
                    "Relacionar receitas recebidas e despesas/fornecimentos declarados por campanhas no TSE com "
                    "contratos PNCP de empresas identificadas pelo mesmo CNPJ ou por relações societárias documentadas."
                ),
                "method": (
                    "Construir componentes de empresas por relações QSA socio_de e estabelecimento_de; "
                    "identificar componentes com relações doou_para ou forneceu_para_campanha para candidaturas "
                    "e fornecedor_em para contratos PNCP, usando somente relações sustentadas por evidências."
                ),
                "limitations": (
                    "A coexistência de doações eleitorais e contratos públicos não demonstra influência, "
                    "favorecimento, conflito de interesses ou irregularidade. Regras legais variam por eleição, "
                    "tipo de doador e período. Esta regra não avalia elegibilidade jurídica da doação, "
                    "temporalidade causal, execução contratual, pagamentos ou contrapartidas. Dados podem "
                    "estar incompletos ou em atualização; verifique as fontes originais."
                ),
                "default_severity": AnalysisRule.Severity.INFO,
                "parameters": {
                    "minimum_campaign_movements": movement_min,
                    "minimum_contracts": contract_min,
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
                "minimum_campaign_movements": movement_min,
                "minimum_contracts": contract_min,
                "max_relationships": limit,
                "election_year": options.get("ano_eleitoral"),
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
            donation_edges = list(
                Relationship.objects.filter(
                    relationship_type="doou_para",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.COMPANY,
                    target_entity__entity_type=Entity.Type.PERSON,
                ).distinct().select_related("source_entity", "target_entity").prefetch_related("evidence")[:limit]
            )
            campaign_expense_edges = list(
                Relationship.objects.filter(
                    relationship_type="forneceu_para_campanha",
                    status__in=VALID_STATUSES,
                    evidence__isnull=False,
                    source_entity__entity_type=Entity.Type.COMPANY,
                    target_entity__entity_type=Entity.Type.PERSON,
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

            election_year = options.get("ano_eleitoral")
            if election_year:
                year_matches = lambda edge: any(
                    str((item.metadata.get("record") or item.metadata.get("summary", {})).get("ano")) == str(election_year)
                    for item in edge.evidence.all()
                )
                donation_edges = [edge for edge in donation_edges if year_matches(edge)]
                campaign_expense_edges = [edge for edge in campaign_expense_edges if year_matches(edge)]

            adjacency = defaultdict(set)
            edges_by_node = defaultdict(list)
            all_company_ids = set()
            for edge in ownership_edges:
                left, right = edge.source_entity_id, edge.target_entity_id
                adjacency[left].add(right)
                adjacency[right].add(left)
                edges_by_node[left].append(edge)
                edges_by_node[right].append(edge)
                all_company_ids.update((left, right))
            for edge in donation_edges + campaign_expense_edges + supplier_edges:
                company_id = edge.source_entity_id
                adjacency[company_id]
                all_company_ids.add(company_id)

            campaign_edges_by_company = defaultdict(list)
            for edge in donation_edges + campaign_expense_edges:
                campaign_edges_by_company[edge.source_entity_id].append(edge)
            suppliers_by_company = defaultdict(list)
            for edge in supplier_edges:
                suppliers_by_company[edge.source_entity_id].append(edge)
            agencies_by_contract = defaultdict(list)
            for edge in agency_edges:
                agencies_by_contract[edge.target_entity_id].append(edge)

            visited = set()
            groups_found = alerts_created = 0
            for start_node in all_company_ids:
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

                group_campaign_edges = [
                    edge for company_id in component
                    for edge in campaign_edges_by_company.get(company_id, [])
                ]
                group_suppliers = [
                    edge for company_id in component
                    for edge in suppliers_by_company.get(company_id, [])
                ]
                if len(group_campaign_edges) < movement_min or len(group_suppliers) < contract_min:
                    continue
                groups_found += 1

                candidates = list({
                    edge.target_entity_id: edge.target_entity
                    for edge in group_campaign_edges
                }.values())
                contract_ids = {edge.target_entity_id for edge in group_suppliers}
                group_agency_edges = {
                    edge.pk: edge
                    for contract_id in contract_ids
                    for edge in agencies_by_contract.get(contract_id, [])
                }
                company_entities = list(Entity.objects.filter(pk__in=component).order_by("name"))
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
                    + group_campaign_edges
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
                    "companies": sorted(str(item.pk) for item in company_entities),
                    "candidates": sorted(str(item.pk) for item in candidates),
                    "contracts": sorted(str(item.pk) for item in contracts),
                    "relationships": sorted(str(item.pk) for item in all_relationships),
                }
                fingerprint = hashlib.sha256(
                    json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                company_names = ", ".join(item.name for item in company_entities[:8])
                candidate_names = ", ".join(item.name for item in candidates[:8])
                agency_names = ", ".join(item.name for item in agencies[:8]) or "órgãos não identificados"
                with transaction.atomic():
                    alert, was_created = Alert.objects.get_or_create(
                        rule=rule,
                        fingerprint=fingerprint,
                        defaults={
                            "analysis_run": run,
                            "title": "Empresa com movimentação financeira de campanha também aparece em contratos públicos",
                            "summary": (
                                f"O componente reúne {len(company_entities)} empresas, "
                                f"{sum(1 for edge in group_campaign_edges if edge.relationship_type == 'doou_para')} relações de doação e "
                                f"{sum(1 for edge in group_campaign_edges if edge.relationship_type == 'forneceu_para_campanha')} relações de fornecimento de campanha para {len(candidates)} candidaturas "
                                f"e {len(contracts)} contratos PNCP."
                            ),
                            "rationale": (
                                f"Empresas conectadas: {company_names}. Candidaturas com movimentação financeira: "
                                f"{candidate_names}. Órgãos dos contratos PNCP: {agency_names}. "
                                "A conexão usa CNPJ e relações societárias/estabelecimento documentadas."
                            ),
                            "limitations": rule.limitations,
                            "severity": AnalysisRule.Severity.INFO,
                        },
                    )
                    alert.entities.add(*company_entities, *candidates, *contracts, *agencies)
                    alert.relationships.add(*all_relationships)
                    alert.evidence.add(*all_evidence.values())
                alerts_created += int(was_created)

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = (
                len(ownership_edges) + len(donation_edges) + len(campaign_expense_edges) + len(supplier_edges) + len(agency_edges)
            )
            run.alerts_created = alerts_created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise de financiamento concluída. Relações examinadas: {run.records_examined}; "
                f"componentes com doações e contratos: {groups_found}; novos alertas: {alerts_created}."
            ))
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise de financiamento eleitoral: {exc}") from exc
