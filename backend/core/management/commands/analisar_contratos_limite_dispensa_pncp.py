"""Vários contratos do mesmo fornecedor, no mesmo órgão, logo abaixo do limite de dispensa por valor.

Limites (art. 75, I e II, Lei 14.133/2021) atualizados pelo Decreto 12.807/2025, em vigor
desde 01/01/2026: inciso I (obras, serviços de engenharia e manutenção de veículos)
R$ 130.984,20; inciso II (demais serviços e compras) R$ 65.492,11. Só contratos assinados
em 2026 são avaliados, pois os limites mudam a cada ano. Os valores devem ser revisados a
cada novo decreto.

O PNCP de contratos não informa a modalidade (dispensa ou não); por isso a regra é um sinal
de padrão de valor, não prova de fracionamento.
"""

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Alert, AnalysisRule, AnalysisRun, Entity, EntityIdentifier, Evidence, Source

SOURCE_NAME = "Portal Nacional de Contratações Públicas (PNCP)"
RULE_KEY = "pncp-contratos-abaixo-limite-dispensa"
RULE_VERSION = "1.0.0"
YEAR = 2026
LIMITS = {"I": Decimal("130984.20"), "II": Decimal("65492.11")}
ENGINEERING_CATEGORY_IDS = {7, 9}  # Obras; Serviços de Engenharia (categoriaProcesso do PNCP)

LIMITATIONS = (
    "O alerta indica apenas que o mesmo fornecedor tem vários contratos do mesmo órgão com valores "
    "logo abaixo do limite legal de dispensa por valor. Não é prova de fracionamento nem de "
    "irregularidade: o PNCP de contratos não informa a modalidade, e os contratos podem ter objetos "
    "distintos, decorrer de licitação, registro de preços ou dispensa legítima, ou ter valores "
    "próximos ao limite por coincidência. O limite aplicado depende da categoria informada "
    "(obras e engenharia no inciso I; demais no inciso II) e vale para contratos assinados em 2026. "
    "O PNCP no NEXO é uma amostra. Toda conclusão exige revisão humana dos contratos de origem."
)


def to_decimal(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None


def norm_cnpj(value):
    digits = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
    return digits if len(digits) == 14 else ""


def signed_year(record):
    text = str(record.get("dataAssinatura") or "")[:4]
    return int(text) if text.isdigit() else None


def limit_for(record):
    category = record.get("categoriaProcesso") or {}
    cid = category.get("id") if isinstance(category, dict) else None
    key = "I" if cid in ENGINEERING_CATEGORY_IDS else "II"
    return key, LIMITS[key]


class Command(BaseCommand):
    help = "Sinaliza contratos do mesmo fornecedor/órgão logo abaixo do limite de dispensa; sinal para revisão humana."

    def add_arguments(self, parser):
        parser.add_argument("--minimo-contratos", type=int, default=3)
        parser.add_argument("--faixa-percentual", type=int, default=90,
                            help="Piso da faixa, em %% do limite (padrão 90).")
        parser.add_argument("--limite-registros", type=int, default=200000)

    def handle(self, *args, **options):
        minimum, floor_pct, limit = options["minimo_contratos"], options["faixa_percentual"], options["limite_registros"]
        if not 2 <= minimum <= 100:
            raise CommandError("--minimo-contratos deve ficar entre 2 e 100.")
        if not 50 <= floor_pct <= 99:
            raise CommandError("--faixa-percentual deve ficar entre 50 e 99.")
        source = Source.objects.filter(name=SOURCE_NAME).first()
        if source is None:
            raise CommandError("Fonte PNCP não cadastrada. Execute uma coleta antes da análise.")
        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Contratos logo abaixo do limite de dispensa no mesmo órgão",
                "version": RULE_VERSION,
                "purpose": "Apontar, para revisão humana, fornecedores com vários contratos de valor logo abaixo do limite de dispensa em um mesmo órgão.",
                "method": (
                    f"Contratos PNCP assinados em {YEAR} (deduplicados por número de controle), valor inicial/global entre "
                    f"{floor_pct}% (inclusive) e 100% (exclusive) do limite do art. 75 (I: R$ 130.984,20 para obras/engenharia; "
                    f"II: R$ 65.492,11 para os demais; Decreto 12.807/2025), agrupados por órgão e fornecedor PJ. "
                    f"Alerta com {minimum} ou mais contratos. Severidade baixa."
                ),
                "limitations": LIMITATIONS,
                "default_severity": AnalysisRule.Severity.LOW,
                "parameters": {"minimum_contracts": minimum, "floor_percent": floor_pct, "year": YEAR},
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")
        run = AnalysisRun.objects.create(
            rule=rule, status=AnalysisRun.Status.RUNNING, started_at=timezone.now(),
            parameters={"minimum_contracts": minimum, "floor_percent": floor_pct, "max_evidence_records": limit},
        )
        try:
            seen, groups, examined, in_band = set(), defaultdict(list), 0, 0
            for ev in Evidence.objects.filter(source=source).order_by("-collected_at")[:limit]:
                record = (ev.metadata or {}).get("record") or (ev.metadata or {}).get("summary")
                if not isinstance(record, dict):
                    continue
                control = str(record.get("numeroControlePNCP") or ev.external_id or ev.pk)
                if control in seen:
                    continue
                seen.add(control)
                examined += 1
                if signed_year(record) != YEAR or str(record.get("tipoPessoa") or "").upper() != "PJ":
                    continue
                value = to_decimal(record.get("valorInicial")) or to_decimal(record.get("valorGlobal"))
                supplier = norm_cnpj(record.get("niFornecedor"))
                agency = norm_cnpj((record.get("orgaoEntidade") or {}).get("cnpj"))
                if not value or not supplier or not agency:
                    continue
                key, cap = limit_for(record)
                if cap * Decimal(floor_pct) / 100 <= value < cap:
                    in_band += 1
                    groups[(agency, supplier, key)].append((control, value, ev, record))

            created_count = found = 0
            for (agency, supplier, key), items in groups.items():
                if len(items) < minimum:
                    continue
                found += 1
                created_count += int(self._alert(rule, run, agency, supplier, key, items, floor_pct))
            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = examined
            run.alerts_created = created_count
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise concluída. Contratos examinados: {examined}; na faixa abaixo do limite: {in_band}; "
                f"grupos órgão×fornecedor com {minimum}+ contratos: {found}; novos alertas: {created_count}."
            ))
            self.stdout.write("Lembrete: alerta é sinal para revisão humana, não prova de fracionamento.")
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise de limite de dispensa: {exc}") from exc

    def _alert(self, rule, run, agency, supplier, key, items, floor_pct):
        controls = sorted(i[0] for i in items)
        fingerprint = hashlib.sha256(json.dumps(
            {"rule": rule.key, "version": rule.version, "agency": agency, "supplier": supplier, "contracts": controls},
            sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        first = items[0][3]
        supplier_name = str(first.get("nomeRazaoSocialFornecedor") or supplier)
        agency_name = str((first.get("orgaoEntidade") or {}).get("razaoSocial") or agency)
        total = sum(i[1] for i in items)
        cap = LIMITS[key]
        with transaction.atomic():
            alert, created = Alert.objects.get_or_create(
                rule=rule, fingerprint=fingerprint,
                defaults={
                    "analysis_run": run,
                    "title": "Vários contratos do mesmo fornecedor logo abaixo do limite de dispensa — revisar",
                    "summary": (
                        f"{supplier_name} tem {len(items)} contratos assinados em {YEAR} com {agency_name}, cada um entre "
                        f"{floor_pct}% e 100% do limite de R$ {cap:,.2f} (art. 75, inciso {key}); soma: R$ {total:,.2f}."
                    ),
                    "rationale": (
                        f"Contratos PNCP agrupados por órgão e fornecedor, com valor na faixa de {floor_pct}% a 100% do limite "
                        f"do inciso {key} (Decreto 12.807/2025). Contratos: {', '.join(controls)}. "
                        "Sinal para revisão humana; a modalidade e o objeto não foram avaliados."
                    ),
                    "limitations": rule.limitations,
                    "severity": AnalysisRule.Severity.LOW,
                },
            )
            alert.evidence.add(*[i[2] for i in items])
            for ctype, cnpj, name in ((Entity.Type.COMPANY, supplier, supplier_name), (Entity.Type.PUBLIC_BODY, agency, agency_name)):
                entity = self._entity(ctype, cnpj, name, items[0][2])
                if entity is not None:
                    alert.entities.add(entity)
        return created

    @staticmethod
    def _entity(entity_type, cnpj, name, evidence):
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.CNPJ, value=cnpj, entity__entity_type=entity_type,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            return None
        if matches:
            return matches[0].entity
        entity = Entity.objects.create(entity_type=entity_type, name=name)
        EntityIdentifier.objects.create(entity=entity, identifier_type=EntityIdentifier.Type.CNPJ, value=cnpj,
                                        issuer="PNCP", source_evidence=evidence)
        entity.source_evidence.add(evidence)
        return entity
