from html import escape
from io import BytesIO
from urllib.parse import urlparse

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

from .models import EntityIdentifier, InvestigationCase, PublicRole


RELATIONSHIP_LABELS = {
    "socio_de": "Sócio de",
    "estabelecimento_de": "Estabelecimento de",
    "fornecedor_em": "Fornecedor no contrato",
    "orgao_contratante_de": "Órgão contratante",
    "doou_para": "Doou para campanha",
    "forneceu_para_campanha": "Fornecedor de campanha",
    "mandato_documentado_em": "Mandato documentado em",
    "despesa_parlamentar_com": "Despesa parlamentar com",
    "apresentou_proposicao": "Apresentou proposição",
    "contratado_por": "Contratado por",
}


def _paragraph_text(value):
    return escape(str(value or "")).replace("\n", "<br/>")


def _safe_link(url):
    parsed = urlparse(str(url or ""))
    return parsed.geturl() if parsed.scheme in {"http", "https"} else ""


def _evidence_text(evidence):
    link = _safe_link(evidence.source_url)
    source = escape(evidence.source.name)
    identifier = escape(evidence.external_id or "Registro sem identificador externo")
    url_line = f'<br/><link href="{escape(link, quote=True)}" color="#315b43">Consultar fonte</link>' if link else ""
    archive = "Arquivo canônico arquivado" if evidence.storage_key else "Arquivo canônico não disponível"
    record = evidence.metadata.get("record", {})
    detail_labels = {
        "ano": "Ano",
        "familia": "Família",
        "nome_candidato": "Candidato",
        "nome_contraparte": "Contraparte",
        "nome_socio": "Sócio",
        "qualificacao_socio": "Qualificação societária",
        "valor": "Valor declarado (R$)",
        "data_lancamento": "Data do lançamento",
        "data_entrada_sociedade": "Entrada na sociedade",
        "descricao_lancamento": "Descrição",
        "partido": "Partido",
        "uf_candidato": "UF",
        "numeroControlePNCP": "Controle PNCP",
        "nomeRazaoSocialFornecedor": "Fornecedor",
        "valorGlobal": "Valor global",
        "dataAssinatura": "Data de assinatura",
    }
    details = [
        f"{escape(label)}: {escape(str(record[key]))}"
        for key, label in detail_labels.items()
        if isinstance(record, dict) and record.get(key) not in (None, "")
    ]
    agency = record.get("orgaoEntidade") if isinstance(record, dict) else None
    if isinstance(agency, dict) and agency.get("razaoSocial"):
        details.append(f"Órgão: {escape(str(agency['razaoSocial']))}")
    detail_line = "<br/>".join(details)
    return (
        f"<b>{source}</b> — {identifier}<br/>"
        f"{detail_line + '<br/>' if detail_line else ''}"
        f"SHA-256: {escape(evidence.sha256)}<br/>"
        f"Coletado em: {evidence.collected_at:%d/%m/%Y %H:%M UTC}<br/>"
        f"{archive}{url_line}"
    )


def _section(story, title, style):
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(escape(title), style))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#9aaa9c")))
    story.append(Spacer(1, 2 * mm))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def investigation_case_report(request, case_id):
    case = get_object_or_404(
        InvestigationCase.objects.select_related("created_by", "assigned_to").prefetch_related(
            "entities",
            "relationships__source_entity",
            "relationships__target_entity",
            "relationships__evidence__source",
            "alerts__rule",
            "alerts__evidence__source",
            "evidence__source",
            "notes__author",
            "events__actor",
        ),
        pk=case_id,
    )
    if case.classification == InvestigationCase.Classification.RESTRICTED and not request.user.is_staff:
        raise Http404

    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="NexoTitle", parent=styles["Title"], fontName="Helvetica-Bold",
        fontSize=18, leading=22, textColor=colors.HexColor("#1c2a21"),
        alignment=TA_CENTER, spaceAfter=4 * mm,
    ))
    styles.add(ParagraphStyle(
        name="NexoSubtitle", parent=styles["Normal"], fontSize=8,
        leading=11, textColor=colors.HexColor("#526457"), alignment=TA_CENTER,
    ))
    styles.add(ParagraphStyle(
        name="NexoHeading", parent=styles["Heading2"], fontName="Helvetica-Bold",
        fontSize=11, leading=14, textColor=colors.HexColor("#294b35"),
    ))
    styles.add(ParagraphStyle(
        name="NexoBody", parent=styles["BodyText"], fontSize=8.5,
        leading=12, textColor=colors.HexColor("#202820"), spaceAfter=2 * mm,
    ))
    styles.add(ParagraphStyle(
        name="NexoSmall", parent=styles["BodyText"], fontSize=7,
        leading=9, textColor=colors.HexColor("#526457"), spaceAfter=1.5 * mm,
    ))

    story = [
        Paragraph("NEXO — INTELIGÊNCIA INVESTIGATIVA", styles["NexoTitle"]),
        Paragraph("DOSSIÊ DE INVESTIGAÇÃO", styles["NexoSubtitle"]),
        Spacer(1, 7 * mm),
        Paragraph(
            f"<b>{escape(case.reference)}</b> — {_paragraph_text(case.title)}",
            styles["Heading1"],
        ),
        Paragraph(
            f"Classificação: {escape(case.get_classification_display())} · "
            f"Status: {escape(case.get_status_display())} · "
            f"Prioridade: {escape(case.get_priority_display())}",
            styles["NexoSmall"],
        ),
        Paragraph(
            f"Criado por: {escape(case.created_by.get_username())} · "
            f"Responsável: {escape(case.assigned_to.get_username() if case.assigned_to else 'Não atribuído')} · "
            f"Gerado em: {timezone.now():%d/%m/%Y %H:%M UTC}",
            styles["NexoSmall"],
        ),
    ]

    sections = (
        ("Objetivo", case.objective),
        ("Hipótese de trabalho", case.hypothesis),
        ("Escopo", case.scope),
        ("Metodologia", case.methodology),
        ("Conclusão registrada", case.conclusion),
        ("Limitações", case.limitations),
    )
    for heading, body in sections:
        if body:
            _section(story, heading, styles["NexoHeading"])
            story.append(Paragraph(_paragraph_text(body), styles["NexoBody"]))

    entities = list(case.entities.all().order_by("entity_type", "name"))
    _section(story, f"Entidades vinculadas ({len(entities)})", styles["NexoHeading"])
    if entities:
        for entity in entities:
            story.append(Paragraph(
                f"<b>{escape(entity.get_entity_type_display())}: {escape(entity.name)}</b>"
                + (f"<br/>{_paragraph_text(entity.description)}" if entity.description else ""),
                styles["NexoBody"],
            ))
    else:
        story.append(Paragraph("Nenhuma entidade vinculada.", styles["NexoSmall"]))

    identifiers = list(
        EntityIdentifier.objects.filter(entity__in=entities).select_related(
            "entity", "source_evidence__source",
        ).order_by("entity__name", "identifier_type", "value")
    )
    _section(story, f"Identificadores públicos ({len(identifiers)})", styles["NexoHeading"])
    if identifiers:
        for identifier in identifiers:
            story.append(Paragraph(
                f"<b>{escape(identifier.entity.name)}</b> — "
                f"{escape(identifier.get_identifier_type_display())}: {escape(identifier.value)}<br/>"
                f"Emissor: {escape(identifier.issuer or 'não informado')} · "
                f"Vigência: {identifier.valid_from or 'não informada'} a "
                f"{identifier.valid_to or 'em aberto'}",
                styles["NexoBody"],
            ))
            if identifier.source_evidence_id:
                story.append(Paragraph(_evidence_text(identifier.source_evidence), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhum identificador público vinculado.", styles["NexoSmall"]))

    public_roles = list(
        PublicRole.objects.filter(person__in=entities).exclude(
            status=PublicRole.Status.REJECTED,
        ).select_related(
            "person", "organization", "primary_evidence__source",
        ).prefetch_related(
            "evidence__source",
        ).order_by("person__name", "-valid_from")
    )
    _section(story, f"Cargos e vínculos públicos ({len(public_roles)})", styles["NexoHeading"])
    if public_roles:
        for role in public_roles:
            story.append(Paragraph(
                f"<b>{escape(role.person.name)} — {escape(role.role_name)}</b><br/>"
                f"Categoria: {escape(role.get_category_display())} · "
                f"Organização: {escape(role.organization.name if role.organization else 'não identificada')}<br/>"
                f"Status: {escape(role.get_status_display())} · "
                f"Vigência: {role.valid_from or 'não informada'} a {role.valid_to or 'em aberto'}",
                styles["NexoBody"],
            ))
            for evidence in role.evidence.all():
                story.append(Paragraph(_evidence_text(evidence), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhum cargo ou vínculo público documentado.", styles["NexoSmall"]))

    relationships = list(case.relationships.all().order_by("relationship_type", "created_at"))
    _section(story, f"Relacionamentos vinculados ({len(relationships)})", styles["NexoHeading"])
    if relationships:
        for relationship in relationships:
            story.append(KeepTogether([
                Paragraph(
                    f"<b>{escape(relationship.source_entity.name)} → "
                    f"{escape(relationship.target_entity.name)}</b> "
                    f"({escape(RELATIONSHIP_LABELS.get(relationship.relationship_type, relationship.relationship_type))})",
                    styles["NexoBody"],
                ),
                Paragraph(
                    _paragraph_text(relationship.description)
                    + f"<br/>Status: {escape(relationship.get_status_display())} · "
                    f"Vigência: {relationship.valid_from or 'não informada'} a {relationship.valid_to or 'em aberto'}",
                    styles["NexoSmall"],
                ),
            ]))
            for evidence in relationship.evidence.all():
                story.append(Paragraph(_evidence_text(evidence), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhum relacionamento vinculado.", styles["NexoSmall"]))

    alerts = list(case.alerts.all().order_by("-created_at"))
    _section(story, f"Alertas vinculados ({len(alerts)})", styles["NexoHeading"])
    if alerts:
        for alert in alerts:
            story.append(KeepTogether([
                Paragraph(
                    f"<b>{escape(alert.title)}</b> — {escape(alert.get_severity_display())}",
                    styles["NexoBody"],
                ),
                Paragraph(_paragraph_text(alert.summary), styles["NexoBody"]),
                Paragraph(
                    f"<b>Racional:</b> {_paragraph_text(alert.rationale)}<br/>"
                    f"<b>Limitações:</b> {_paragraph_text(alert.limitations)}",
                    styles["NexoSmall"],
                ),
            ]))
            for evidence in alert.evidence.all():
                story.append(Paragraph(_evidence_text(evidence), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhum alerta vinculado.", styles["NexoSmall"]))

    evidence_items = list(case.evidence.all().select_related("source").order_by("-collected_at"))
    _section(story, f"Evidências do caso ({len(evidence_items)})", styles["NexoHeading"])
    if evidence_items:
        for evidence in evidence_items:
            story.append(Paragraph(_evidence_text(evidence), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhuma evidência vinculada diretamente ao caso.", styles["NexoSmall"]))

    notes = list(case.notes.all().select_related("author").order_by("created_at"))
    _section(story, f"Notas de investigação ({len(notes)})", styles["NexoHeading"])
    if notes:
        for note in notes:
            story.append(Paragraph(
                f"<b>{escape(note.author.get_username())}</b> · {note.created_at:%d/%m/%Y %H:%M UTC}",
                styles["NexoSmall"],
            ))
            story.append(Paragraph(_paragraph_text(note.body), styles["NexoBody"]))
    else:
        story.append(Paragraph("Nenhuma nota registrada.", styles["NexoSmall"]))

    events = list(case.events.all().select_related("actor").order_by("created_at"))
    _section(story, f"Histórico de auditoria ({len(events)})", styles["NexoHeading"])
    if events:
        for event in events:
            story.append(Paragraph(
                f"<b>{event.created_at:%d/%m/%Y %H:%M UTC}</b> · "
                f"{escape(event.actor.get_username())} · {escape(event.event_type)}",
                styles["NexoSmall"],
            ))
            if event.details:
                story.append(Paragraph(_paragraph_text(event.details), styles["NexoSmall"]))
    else:
        story.append(Paragraph("Nenhum evento registrado.", styles["NexoSmall"]))

    story.extend([
        Spacer(1, 5 * mm),
        HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#9aaa9c")),
        Paragraph(
            "Este dossiê reúne registros armazenados no NEXO na data de geração. "
            "Alertas e hipóteses não constituem prova de irregularidade ou culpa. "
            "Confirme vigência, contexto e conteúdo nas fontes oficiais originais. "
            "O hash permite verificar integridade do arquivo canônico arquivado, "
            "mas não comprova autoria ou veracidade da informação.",
            styles["NexoSmall"],
        ),
    ])

    def draw_page(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#9aaa9c"))
        canvas.line(18 * mm, 15 * mm, A4[0] - 18 * mm, 15 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#526457"))
        canvas.drawString(18 * mm, 10 * mm, f"NEXO · {case.reference} · {case.get_classification_display()}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {document.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=21 * mm,
        title=f"Dossiê {case.reference} — {case.title}",
        author="NEXO — Inteligência Investigativa",
    )
    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    buffer.seek(0)
    filename = f"dossie-{case.reference.lower()}.pdf"
    response = FileResponse(buffer, as_attachment=True, filename=filename, content_type="application/pdf")
    response["Cache-Control"] = "private, no-store"
    return response
