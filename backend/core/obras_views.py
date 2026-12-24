"""API de obras e casos investigáveis (sinais para revisão humana)."""
from django.db.models import Count, Max, Sum
from django.http import HttpResponse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Alert, PublicWork, WorkSignal
from .obras import DISCLAIMER, build_dossier
from .quota import quota_status


def work_dict(work):
    return {"id": str(work.id), "title": work.title, "agency": work.agency_name,
            "company": work.company_name, "company_cnpj": work.company_cnpj,
            "municipality": work.municipality_name, "uf": work.state_abbreviation,
            "status": work.status, "contracted_value": str(work.contracted_value or ""),
            "paid_value": str(work.paid_value or ""), "amendments_count": work.amendments_count,
            "planned_end_at": work.planned_end_at, "source_url": work.source_url,
            "signal_count": getattr(work, "signal_count", None),
            "max_score": getattr(work, "max_score", None)}


@api_view(["GET"])
def obras_list(request):
    qs = PublicWork.objects.annotate(signal_count=Count("signals"),
                                     max_score=Max("signals__score"))
    for param, field in [("uf", "state_abbreviation"), ("status", "status"),
                         ("empresa_cnpj", "company_cnpj"), ("orgao_cnpj", "agency_cnpj")]:
        if request.query_params.get(param):
            qs = qs.filter(**{field: request.query_params[param]})
    if request.query_params.get("score_min"):
        qs = qs.filter(max_score__gte=int(request.query_params["score_min"]))
    if request.query_params.get("q"):
        qs = qs.filter(title__icontains=request.query_params["q"])
    qs = qs.order_by("-max_score", "-updated_at")[:200]
    return Response({"disclaimer": DISCLAIMER, "results": [work_dict(w) for w in qs]})


@api_view(["GET"])
def obra_detail(request, work_id):
    work = PublicWork.objects.get(id=work_id)
    signals = work.signals.all()
    return Response({"disclaimer": DISCLAIMER, "work": work_dict(work),
                     "signals": [{"rule": s.rule_key, "title": s.title,
                                  "explanation": s.explanation, "score": s.score,
                                  "status": s.status} for s in signals],
                     "evidence": [{"sha256": e.sha256, "source_url": e.source_url,
                                   "collected_at": e.collected_at} for e in work.evidence.all()]})


@api_view(["GET"])
def obra_dossie(request, work_id):
    work = PublicWork.objects.get(id=work_id)
    response = HttpResponse(build_dossier(work, work.signals.all()),
                            content_type="text/markdown; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="dossie-obra-{work.id}.md"'
    return response


@api_view(["GET"])
def casos_investigaveis(request):
    """Fila única: alertas + obras com sinal, ordenados por score."""
    alerts = Alert.objects.exclude(status="dismissed").order_by("-score")[:100]
    works = (PublicWork.objects.annotate(max_score=Max("signals__score"),
                                         signal_count=Count("signals"))
             .filter(signal_count__gt=0).order_by("-max_score")[:100])
    return Response({"disclaimer": DISCLAIMER,
                     "alerts": [{"id": str(a.id), "title": a.title, "score": a.score,
                                 "severity": a.severity, "status": a.status} for a in alerts],
                     "obras": [work_dict(w) for w in works],
                     "quota": quota_status(),
                     "totals": {"obras": PublicWork.objects.count(),
                                "sinais_obras": WorkSignal.objects.count(),
                                "valor_contratado_obras": str(PublicWork.objects.aggregate(
                                    total=Sum("contracted_value"))["total"] or 0)}})
