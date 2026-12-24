"""Cruza empresas sancionadas (CGU CEIS/CNEP) com contratos/compras do TCE-RJ.

O cruzamento é feito somente por CNPJ normalizado (14 dígitos):

- Lado CGU: ``metadata.record.pessoa.cnpj`` das evidências das fontes
  "Portal da Transparência — CEIS" e "Portal da Transparência — CNEP",
  conforme gravado por ``coletar_sancoes_cgu``.
- Lado TCE-RJ: o coletor ``coletar_tcerj`` preserva o registro bruto da API
  em ``metadata.record`` sem normalizar campos, e o schema dos endpoints
  ``contratos_estado``/``compras_diretas_estado`` não é fixo no código.
  Por isso a extração é defensiva: varre o registro recursivamente e só
  aceita valores de 14 dígitos vindos de chaves cujo nome indica documento
  do fornecedor/contratado (contém "cnpj", ou "documento"/"cpf" junto de
  "fornecedor"/"contratado"/"empresa"), excluindo chaves de órgão/
  contratante. Limitação: se um registro trouxer o CNPJ do fornecedor em
  chave com nome inesperado, ele não será cruzado (falso negativo é
  preferível a falso positivo); CNPJs alfanuméricos também não casam,
  pois a normalização aqui é só de dígitos.

Um alerta significa apenas que o mesmo CNPJ consta num cadastro de sanções
e num registro do TCE-RJ. Não é prova de corrupção nem de irregularidade:
a sanção pode ter período/âmbito específicos, o contrato pode ser anterior
a ela, e toda conclusão exige revisão humana das evidências.
"""

import hashlib
import json
import re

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


RULE_KEY = "sancionado-cgu-em-registro-tcerj"
RULE_VERSION = "1.0.0"
SANCTION_SOURCES = {
    "Portal da Transparência — CEIS": "CEIS",
    "Portal da Transparência — CNEP": "CNEP",
}
TCERJ_SOURCE_NAME = "TCE-RJ — API de Dados Abertos"
TCERJ_ENDPOINTS = ("contratos_estado", "compras_diretas_estado")

LIMITATIONS = (
    "O alerta indica apenas coincidência de CNPJ entre um cadastro de sanções "
    "da CGU (CEIS/CNEP) e um registro de contrato/compra direta do TCE-RJ. "
    "Não é prova de corrupção ou irregularidade: a sanção pode ter período e "
    "âmbito específicos (por exemplo, impedir de contratar só com determinado "
    "ente), o registro do TCE-RJ pode ser anterior à sanção ou referente a "
    "contrato já encerrado, e os dados dependem do que os jurisdicionados "
    "informaram ao TCE-RJ. A extração do CNPJ do fornecedor é defensiva "
    "(chaves com nome de documento do fornecedor/contratado), então podem "
    "existir cruzamentos não detectados. Toda conclusão exige revisão humana "
    "das evidências, das datas e do alcance da sanção."
)

_SUPPLIER_HINTS = ("fornecedor", "contratado", "empresa", "credor", "beneficiario")
_AGENCY_HINTS = ("orgao", "contratante", "unidade", "jurisdicionado", "entidade_contratante")
_CNPJ_VALUE = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")


def normalize_cnpj_digits(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if len(digits) == 14 else ""


def format_cnpj(digits):
    return f"{digits[:2]}.{digits[2:5]}.{digits[5:8]}/{digits[8:12]}-{digits[12:]}"


def _walk(node, key_path=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, f"{key_path}.{key}" if key_path else str(key))
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item, key_path)
    else:
        yield key_path, node


def extract_supplier_cnpjs(record):
    """CNPJs de fornecedor/contratado num registro bruto do TCE-RJ."""
    found = set()
    if not isinstance(record, dict):
        return found
    for key_path, value in _walk(record):
        key = key_path.lower()
        leaf = key.rsplit(".", 1)[-1]
        if any(hint in key for hint in _AGENCY_HINTS) and not any(
            hint in key for hint in _SUPPLIER_HINTS
        ):
            continue
        is_document_key = "cnpj" in leaf or (
            ("documento" in leaf or "cpf" in leaf or "identificador" in leaf)
            and any(hint in key for hint in _SUPPLIER_HINTS)
        )
        if not is_document_key:
            continue
        for match in _CNPJ_VALUE.findall(str(value or "")):
            digits = normalize_cnpj_digits(match)
            if digits:
                found.add(digits)
    return found


def _first_value(record, hints, exclude=()):
    for key_path, value in _walk(record):
        key = key_path.lower()
        if any(hint in key for hint in hints) and not any(
            bad in key for bad in exclude
        ):
            text = str(value or "").strip()
            if text:
                return text
    return ""


class Command(BaseCommand):
    help = (
        "Sinaliza empresas sancionadas (CGU CEIS/CNEP) cujo CNPJ também "
        "aparece em contratos/compras diretas do TCE-RJ, para revisão humana."
    )

    def add_arguments(self, parser):
        parser.add_argument("--limite-registros", type=int, default=50000)

    def handle(self, *args, **options):
        limit = options["limite_registros"]
        if limit < 1 or limit > 200000:
            raise CommandError("--limite-registros deve ficar entre 1 e 200000.")

        sanction_sources = list(
            Source.objects.filter(name__in=SANCTION_SOURCES)
        )
        tcerj_source = Source.objects.filter(name=TCERJ_SOURCE_NAME).first()
        if not sanction_sources or tcerj_source is None:
            raise CommandError(
                "Fontes CGU (CEIS/CNEP) e/ou TCE-RJ não cadastradas. "
                "Execute as coletas antes da análise."
            )

        rule, _ = AnalysisRule.objects.get_or_create(
            key=RULE_KEY,
            defaults={
                "name": "Empresa sancionada aparece em registro do TCE-RJ",
                "version": RULE_VERSION,
                "purpose": (
                    "Apontar, para revisão humana, empresas cujo CNPJ consta "
                    "em cadastro de sanções da CGU e também em contrato ou "
                    "compra direta publicado pelo TCE-RJ."
                ),
                "method": (
                    "Cruzamento por CNPJ normalizado (14 dígitos) entre "
                    "evidências CEIS/CNEP (record.pessoa.cnpj) e evidências "
                    "TCE-RJ dos endpoints contratos_estado e "
                    "compras_diretas_estado (CNPJ extraído de chaves de "
                    "documento do fornecedor/contratado do registro bruto)."
                ),
                "limitations": LIMITATIONS,
                "default_severity": AnalysisRule.Severity.HIGH,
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
            sanctioned = {}  # cnpj -> list[(registry, evidence, record)]
            for evidence in (
                Evidence.objects.filter(source__in=sanction_sources)
                .select_related("source")
                .order_by("-collected_at")[:limit]
            ):
                record = (evidence.metadata or {}).get("record", {})
                if not isinstance(record, dict):
                    continue
                cnpj = normalize_cnpj_digits(
                    (record.get("pessoa") or {}).get("cnpj")
                )
                if cnpj:
                    registry = SANCTION_SOURCES[evidence.source.name]
                    sanctioned.setdefault(cnpj, []).append(
                        (registry, evidence, record)
                    )

            examined = matches = created_count = 0
            tcerj_rows = (
                Evidence.objects.filter(source=tcerj_source)
                .order_by("-collected_at")[:limit]
            )
            for evidence in tcerj_rows:
                metadata = evidence.metadata or {}
                if metadata.get("endpoint") not in TCERJ_ENDPOINTS:
                    continue
                examined += 1
                record = (metadata.get("record") or metadata.get("summary", {}))
                for cnpj in extract_supplier_cnpjs(record):
                    for registry, sanction_evidence, sanction_record in sanctioned.get(cnpj, []):
                        matches += 1
                        created_count += int(self._create_alert(
                            rule, run, cnpj, registry,
                            sanction_evidence, sanction_record,
                            evidence, metadata.get("endpoint"), record,
                        ))

            run.status = AnalysisRun.Status.SUCCEEDED
            run.records_examined = examined
            run.alerts_created = created_count
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "status", "records_examined", "alerts_created", "finished_at",
            ])
            self.stdout.write(self.style.SUCCESS(
                f"Análise concluída. CNPJs sancionados conhecidos: {len(sanctioned)}; "
                f"registros TCE-RJ examinados: {examined}; cruzamentos: {matches}; "
                f"novos alertas: {created_count}."
            ))
            self.stdout.write(
                "Lembrete: alerta é sinal para revisão humana, não é prova de "
                "corrupção ou irregularidade. Confira período e âmbito da sanção."
            )
        except Exception as exc:
            run.status = AnalysisRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na análise CGU×TCE-RJ: {exc}") from exc

    def _create_alert(self, rule, run, cnpj, registry, sanction_evidence,
                      sanction_record, tcerj_evidence, endpoint, tcerj_record):
        fingerprint = hashlib.sha256(json.dumps({
            "rule": rule.key,
            "version": rule.version,
            "cnpj": cnpj,
            "registry": registry,
            "sanction_evidence": str(sanction_evidence.id),
            "tcerj_evidence": str(tcerj_evidence.id),
        }, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

        person = sanction_record.get("pessoa") or {}
        company_name = str(person.get("nome") or format_cnpj(cnpj))
        sanction_type = (
            (sanction_record.get("tipo_sancao") or {}).get("descricao")
            or (sanction_record.get("tipo_sancao") or {}).get("descricaoResumida")
            or "não informado"
        )
        sanction_start = sanction_record.get("data_inicio_sancao") or "não informada"
        sanction_end = sanction_record.get("data_fim_sancao") or "não informada"
        agency = _first_value(
            tcerj_record, ("orgao", "contratante", "unidade"),
            exclude=("cnpj", "documento"),
        ) or "não informado no registro"
        value = _first_value(tcerj_record, ("valor",)) or "não informado"
        date = _first_value(
            tcerj_record, ("data_assinatura", "data_contrato", "data_compra", "data_inicio", "data"),
        ) or "não informada"
        kind = "contrato" if endpoint == "contratos_estado" else "compra direta"

        with transaction.atomic():
            alert, was_created = Alert.objects.get_or_create(
                rule=rule,
                fingerprint=fingerprint,
                defaults={
                    "analysis_run": run,
                    "title": (
                        f"Empresa sancionada ({registry}) aparece em {kind} "
                        "do TCE-RJ — revisar"
                    )[:240],
                    "summary": (
                        f"O CNPJ {format_cnpj(cnpj)} ({company_name}) consta no "
                        f"cadastro {registry} da CGU e também aparece como "
                        f"fornecedor/contratado em registro de {kind} do TCE-RJ "
                        f"(órgão: {agency}; valor: {value}; data: {date})."
                    ),
                    "rationale": (
                        f"Cruzamento por CNPJ normalizado entre a evidência "
                        f"{registry} (tipo de sanção: {sanction_type}; início: "
                        f"{sanction_start}; fim: {sanction_end}) e a evidência "
                        f"TCE-RJ do endpoint {endpoint}. É um sinal para "
                        "revisão, não uma conclusão."
                    ),
                    "limitations": LIMITATIONS,
                    "severity": AnalysisRule.Severity.HIGH,
                },
            )
            alert.evidence.add(sanction_evidence, tcerj_evidence)
            company = self._resolve_company(cnpj, company_name, sanction_evidence)
            if company is not None:
                alert.entities.add(company)
        return was_created

    @staticmethod
    def _resolve_company(cnpj, name, evidence):
        # Identificadores podem estar com ou sem formatação.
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
            entity=company,
            identifier_type=EntityIdentifier.Type.CNPJ,
            value=cnpj,
            issuer="Receita Federal",
            source_evidence=evidence,
        )
        company.source_evidence.add(evidence)
        return company
