"""Cruza empresas com sanção no CEIS (CGU) com contratos publicados no PNCP.

Cruzamento por CNPJ normalizado (14 dígitos) entre:

- evidências "Portal da Transparência — CEIS" (``metadata.record.pessoa.cnpj``,
  datas ``data_inicio_sancao``/``data_fim_sancao``, gravadas por
  ``coletar_sancoes_cgu``);
- evidências PNCP de contratos (``metadata.record.niFornecedor``,
  ``dataAssinatura``/``dataVigenciaInicio``/``dataVigenciaFim``).

A vigência da sanção é comparada com a data do contrato. O alerta é um sinal
para revisão humana, não prova: o CEIS tem sanções com alcance restrito (ex.:
só perante o ente sancionador), e os dados cobrem apenas o que foi coletado.
"""

import hashlib
import json
import re
from datetime import datetime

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
    Source,
)


CEIS_SOURCE_NAME = "Portal da Transparência — CEIS"
PNCP_SOURCE_NAME = "Portal Nacional de Contratações Públicas (PNCP)"
RULE_KEY = "ceis-sancao-vigente-em-contrato-pncp"
RULE_VERSION = "1.0.0"

LIMITATIONS = (
    "O alerta indica apenas coincidência de CNPJ entre um registro do CEIS e um contrato "
    "publicado no PNCP, com sobreposição de datas. Não é prova de irregularidade nem "
    "conclusão sobre a legalidade do contrato. O alcance da sanção pode ser restrito (por "
    "exemplo, limitado ao órgão ou ente sancionador, ou a certos tipos de contratação), e "
    "este sistema não avalia esse alcance; também não considera decisões judiciais, "
    "suspensões ou reabilitações posteriores à coleta. O CEIS no NEXO cobre só a janela de "
    "datas coletada e o PNCP é uma amostra, então podem existir cruzamentos não detectados. "
    "Quando falta alguma data, a vigência não pode ser conferida e o sinal é apenas informativo. "
    "Toda conclusão exige revisão humana dos registros de origem."
)

SEVERITY_NOTES = {
    AnalysisRule.Severity.MEDIUM: (
        "Sanção com período que inclui a data do contrato (datas início/fim conferidas)."
    ),
    AnalysisRule.Severity.LOW: (
        "Contrato assinado antes do início da sanção, mas com vigência que alcança o período da sanção."
    ),
    AnalysisRule.Severity.INFO: (
        "Datas insuficientes para conferir a vigência; coincidência apenas de CNPJ."
    ),
}


def normalize_cnpj_digits(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if len(digits) == 14 else ""


def format_cnpj(digits):
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def parse_date(value):
    text = str(value or "").strip()
    if not text:
        return None
    for pattern, size in (("%d/%m/%Y", 10), ("%Y-%m-%d", 10)):
        try:
            return datetime.strptime(text[:size], pattern).date()
        except ValueError:
            continue
    return None


def classify(sanction_start, sanction_end, contract_date, contract_end):
    """Retorna (severidade, motivo) ou None se não há sobreposição."""
    if sanction_start is None or contract_date is None:
        return AnalysisRule.Severity.INFO, "datas_insuficientes"
    if sanction_end and contract_date > sanction_end:
        return None
    if contract_date >= sanction_start:
        return AnalysisRule.Severity.MEDIUM, "contrato_na_vigencia_da_sancao"
    # contrato anterior ao início da sanção: só interessa se a vigência alcança a sanção
    if contract_end and contract_end >= sanction_start:
        return AnalysisRule.Severity.LOW, "vigencia_do_contrato_alcanca_sancao"
    if not contract_end:
        return AnalysisRule.Severity.INFO, "datas_insuficientes"
    return None


class Command(BaseCommand):
    help = (
        "Sinaliza fornecedores do PNCP com sanção no CEIS cuja vigência coincide com "
        "o contrato; sinal para revisão humana, não prova."
    )

    def add_arguments(self, parser):
        parser.add_argument("--limite-registros", type=int, default=200000)

    def handle(self, *args, **options):
        limit = options["limite_registros"]
        if not 1 <= limit <= 500000:
            raise CommandError("--limite-registros deve ficar entre 1 e 500000.")
        ceis_source = Source.objects.filter(name=CEIS_SOURCE_NAME).first()
        pncp_source = Source.objects.filter(name=PNCP_SOURCE_NAME).first()
        if ceis_source is None or pncp_source is None:
            raise CommandError(
                "Fontes CEIS e/ou PNCP não cadastradas. Execute as coletas antes da análise."
            )

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Fornecedor com sanção no CEIS em contrato do PNCP",
                "version": RULE_VERSION,
                "purpose": (
                    "Apontar, para revisão humana, fornecedores cujo CNPJ consta no CEIS "
                    "com período de sanção coincidente com a data de contrato publicado no PNCP."
                ),
                "method": (
                    "Cruzamento por CNPJ (14 dígitos) entre registros CEIS e contratos PNCP "
                    "(deduplicados por número de controle). Severidade: média se a data do "
                    "contrato está entre início e fim da sanção; baixa se o contrato é anterior "
                    "mas sua vigência alcança o início da sanção; informativa se faltam datas. "
                    "Sem sobreposição, nenhum alerta é gerado."
                ),
                "limitations": LIMITATIONS,
                "default_severity": AnalysisRule.Severity.MEDIUM,
                "parameters": {"max_evidence_records": limit},
                "is_active": True,
            },
        )
        if not rule.is_active:
            raise CommandError("A regra está desativada. Reative-a no Django Admin antes de executar.")

        run = AnalysisRun.objects.create(
            rule=rule,
            status=AnalysisRun.Status.RUNNING,
            parameters={"max_evidence_records": limit},
            started_at=timezone.now(),
        )
        try:
            sanctions = {}
            for evidence in Evidence.objects.filter(source=ceis_source).order_by("-collected_at")[:limit]:
                record = (evidence.metadata or {}).get("record") or (evidence.metadata or {}).get("summary")
                if not isinstance(record, dict):
                    continue
                cnpj = normalize_cnpj_digits((record.get("pessoa") or {}).get("cnpj"))
                if cnpj:
                    sanctions.setdefault(cnpj, []).append((evidence, record))

            seen_contracts = set()
            examined = crossings = created_count = 0
            by_severity = {}
            for evidence in Evidence.objects.filter(source=pncp_source).order_by("-collected_at")[:limit]:
                record = (evidence.metadata or {}).get("record") or (evidence.metadata or {}).get("summary")
                if not isinstance(record, dict):
                    continue
                control = str(record.get("numeroControlePNCP") or evidence.external_id or evidence.pk)
                if control in seen_contracts:
                    continue
                seen_contracts.add(control)
                examined += 1
                if str(record.get("tipoPessoa") or "").upper() != "PJ":
                    continue
                cnpj = normalize_cnpj_digits(record.get("niFornecedor"))
                if not cnpj or cnpj not in sanctions:
                    continue
                contract_date = parse_date(record.get("dataAssinatura")) or parse_date(
                    record.get("dataVigenciaInicio")
                ) or parse_date(record.get("dataPublicacaoPncp"))
                contract_end = parse_date(record.get("dataVigenciaFim"))
                for sanction_evidence, sanction_record in sanctions[cnpj]:
                    result = classify(
                        parse_date(sanction_record.get("data_inicio_sancao")),
                        parse_date(sanction_record.get("data_fim_sancao")),
                        contract_date, contract_end,
                    )
                    if result is None:
                        continue
                    severity, reason = result
                    crossings += 1
                    by_severity[severity] = by_severity.get(severity, 0) + 1
                    created_count += int(self._create_alert(
                        rule, run, cnpj, severity, reason, control,
                        sanction_evidence, sanction_record, evidence, record,
                        contract_date,
                    ))

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = examined
            run.alerts_created = created_count
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_examined", "alerts_created", "finished_at"])
            self.stdout.write(self.style.SUCCESS(
                f"Análise concluída. CNPJs com sanção CEIS: {len(sanctions)}; contratos PNCP "
                f"examinados: {examined}; cruzamentos com sobreposição: {crossings} "
                f"({', '.join(f'{k}={v}' for k, v in sorted(by_severity.items())) or 'nenhum'}); "
                f"novos alertas: {created_count}."
            ))
            self.stdout.write(
                "Lembrete: alerta é sinal para revisão humana, não prova. Confira o alcance da sanção."
            )
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise CEIS×PNCP: {exc}") from exc

    def _create_alert(self, rule, run, cnpj, severity, reason, control, sanction_evidence,
                      sanction_record, pncp_evidence, pncp_record, contract_date):
        fingerprint = hashlib.sha256(json.dumps({
            "rule": rule.key, "version": rule.version, "cnpj": cnpj,
            "sanction": str(sanction_evidence.id), "contract": control,
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        name = str(
            (sanction_record.get("pessoa") or {}).get("nome")
            or pncp_record.get("nomeRazaoSocialFornecedor") or format_cnpj(cnpj)
        )
        tipo = (sanction_record.get("tipo_sancao") or {}).get("descricao") or "não informado"
        agency = str((pncp_record.get("orgaoEntidade") or {}).get("razaoSocial") or "não informado")
        value = pncp_record.get("valorGlobal") or pncp_record.get("valorInicial") or "não informado"
        s_start = sanction_record.get("data_inicio_sancao") or "não informada"
        s_end = sanction_record.get("data_fim_sancao") or "não informada"
        c_date = contract_date.strftime("%d/%m/%Y") if contract_date else "não informada"
        with transaction.atomic():
            alert, was_created = Alert.objects.get_or_create(
                rule=rule,
                fingerprint=fingerprint,
                defaults={
                    "analysis_run": run,
                    "title": "Fornecedor com registro no CEIS em contrato do PNCP — revisar vigência",
                    "summary": (
                        f"O CNPJ {format_cnpj(cnpj)} ({name}) consta no CEIS (sanção: {tipo}; início: "
                        f"{s_start}; fim: {s_end}) e aparece como fornecedor no contrato PNCP {control} "
                        f"(órgão: {agency}; valor: {value}; data: {c_date})."
                    ),
                    "rationale": (
                        f"Cruzamento por CNPJ entre as evidências CEIS e PNCP, com comparação das datas. "
                        f"Critério: {SEVERITY_NOTES[severity]} Sinal para revisão humana; "
                        "o alcance da sanção não foi avaliado."
                    ),
                    "limitations": rule.limitations,
                    "severity": severity,
                },
            )
            alert.evidence.add(sanction_evidence, pncp_evidence)
            company = self._resolve_company(cnpj, name, sanction_evidence)
            if company is not None:
                alert.entities.add(company)
        return was_created

    @staticmethod
    def _resolve_company(cnpj, name, evidence):
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.CNPJ,
                value__in=[cnpj, format_cnpj(cnpj)],
                entity__entity_type=Entity.Type.COMPANY,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            return matches[0].entity
        company = Entity.objects.create(entity_type=Entity.Type.COMPANY, name=name)
        EntityIdentifier.objects.create(
            entity=company, identifier_type=EntityIdentifier.Type.CNPJ, value=cnpj,
            issuer="Receita Federal", source_evidence=evidence,
        )
        company.source_evidence.add(evidence)
        return company
