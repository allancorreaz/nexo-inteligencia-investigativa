"""Regras transparentes de sinais em obras públicas.

Cada regra devolve (rule_key, título, explicação, pontos). Score é soma
limitada a 100. Sinal = motivo para revisão humana com fontes oficiais,
NUNCA prova de crime, superfaturamento ou culpa de pessoa/empresa.
"""
import hashlib
from datetime import date
from decimal import Decimal

DISCLAIMER = ("Sinal automatizado para revisão humana a partir de dados públicos "
              "oficiais. Não prova crime, superfaturamento nem culpa; exige "
              "conferência documental antes de qualquer denúncia.")


def _pct(part, whole):
    if not whole or part is None:
        return None
    return float(Decimal(part) / Decimal(whole) * 100)


def evaluate_work(work, today=None, sanctioned_cnpjs=(), agency_company_works=0):
    today = today or date.today()
    signals = []
    contracted, paid = work.contracted_value, work.paid_value
    paid_pct = _pct(paid, contracted)
    progress = float(work.physical_progress_percent) if work.physical_progress_percent is not None else None

    if work.status == "stopped":
        signals.append(("obra_paralisada", "Obra registrada como paralisada",
                        "A fonte oficial indica paralisação; conferir motivo, prazo e pagamentos no período.", 25))
    if work.planned_end_at and work.planned_end_at < today and work.status != "finished":
        days = (today - work.planned_end_at).days
        signals.append(("atraso", f"Prazo vencido há {days} dias sem conclusão registrada",
                        "Data prevista de término passou e a obra não consta concluída na fonte.", min(25, 10 + days // 90 * 5)))
    if work.amendments_count >= 3:
        signals.append(("muitos_aditivos", f"{work.amendments_count} aditivos registrados",
                        "Quantidade alta de aditivos pede conferência de justificativas e limites legais.", 15))
    amend_pct = _pct(work.amendments_value, contracted)
    if amend_pct is not None and amend_pct >= 25:
        signals.append(("aditivos_valor", f"Aditivos somam {amend_pct:.0f}% do valor contratado",
                        "Aditivos relevantes em relação ao contrato original; conferir objeto e preços unitários.", 20))
    if paid_pct is not None and paid_pct > 100:
        signals.append(("pago_acima_contratado", f"Pago {paid_pct:.0f}% do contratado",
                        "Valor pago acima do contratado registrado; pode ser aditivo não lançado ou erro da fonte.", 25))
    if paid_pct is not None and progress is not None and paid_pct - progress >= 30:
        signals.append(("pago_vs_fisico", f"Pago {paid_pct:.0f}% x avanço físico {progress:.0f}%",
                        "Descompasso entre pagamento e avanço físico declarado; conferir medições.", 25))
    if work.last_movement_at and (today - work.last_movement_at).days >= 180 and work.status == "in_progress":
        signals.append(("sem_movimento", "Sem movimentação registrada há 180+ dias",
                        "Obra em execução sem atualização recente na fonte oficial.", 15))
    if work.company_cnpj and work.company_cnpj in set(sanctioned_cnpjs):
        signals.append(("empresa_sancionada", "Empresa consta em cadastro de sanções (CEIS/CNEP)",
                        "CNPJ aparece em sanção oficial; conferir vigência, abrangência e data vs contrato.", 30))
    if "dispensa" in (work.procurement_type or "").lower() or "inexig" in (work.procurement_type or "").lower():
        signals.append(("sem_licitacao", "Contratação por dispensa/inexigibilidade",
                        "Sem competição registrada; conferir fundamentação legal e preço de referência.", 10))
    if agency_company_works >= 5:
        signals.append(("concentracao", f"Empresa com {agency_company_works} obras no mesmo órgão",
                        "Concentração de contratos pode ser normal ou sinal de direcionamento; revisar conjunto.", 10))
    return signals


def work_score(signals):
    return min(100, sum(points for *_rest, points in signals))


def signal_fingerprint(work_id, rule_key, explanation):
    return hashlib.sha256(f"{work_id}:{rule_key}:{explanation}".encode()).hexdigest()


def build_dossier(work, signals):
    """Dossiê exportável para denúncia: fatos, fontes, hashes, sem acusação."""
    lines = [f"# Dossiê NEXO — {work.title}", "", DISCLAIMER, "",
             f"- Órgão: {work.agency_name} ({work.agency_cnpj or 'CNPJ não informado'})",
             f"- Empresa: {work.company_name} ({work.company_cnpj or 'CNPJ não informado'})",
             f"- Município/UF: {work.municipality_name}/{work.state_abbreviation}",
             f"- Status na fonte: {work.get_status_display()}",
             f"- Valor contratado: {work.contracted_value} | Pago: {work.paid_value} | "
             f"Aditivos: {work.amendments_count} ({work.amendments_value})",
             f"- Início: {work.started_at} | Fim previsto: {work.planned_end_at} | "
             f"Última movimentação: {work.last_movement_at}",
             f"- Fonte oficial: {work.source_url}", "", "## Sinais para revisão"]
    for signal in signals:
        lines.append(f"- [{signal.score} pts] {signal.title}: {signal.explanation}")
    lines += ["", "## Evidências (SHA-256)"]
    for evidence in work.evidence.all():
        lines.append(f"- {evidence.sha256} — {evidence.source_url} — coletado em {evidence.collected_at}")
    lines += ["", "## Próximo passo sugerido",
              "Conferir documentos originais na fonte, depois protocolar representação "
              "ao TCE/MP competente anexando este dossiê e as fontes."]
    return "\n".join(lines)
