"""Coleta transações do Cartão de Pagamento do Governo Federal (CPGF).

Fonte oficial: Portal da Transparência (CGU), endpoint ``/cartoes``.
Requer chave de API gratuita (header ``chave-api-dados``), lida de
``NEXO_CGU_API_KEY`` ou, por compatibilidade local, de
``PORTAL_TRANSPARENCIA_API_KEY``.

Somente dados oficiais públicos são preservados. O CPF do portador é
guardado exatamente como a API publica (mascarado); nenhum CPF completo
é coletado ou reconstruído. Gasto com cartão corporativo é despesa
pública documentada, não indício de irregularidade.
"""

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import (
    Entity,
    EntityIdentifier,
    Evidence,
    IngestionRun,
    Relationship,
    Source,
)

try:  # Presente no remoto; ausente neste clone local mais antigo.
    from core.source_activation import mark_source_success
except ImportError:  # pragma: no cover - exercitado conforme o clone
    mark_source_success = None


BASE_URL = "https://api.portaldatransparencia.gov.br/api-de-dados"
SOURCE_NAME = "Portal da Transparência — Cartão corporativo (CPGF)"
CONNECTOR_VERSION = "1.0.0"
MONTH_RE = re.compile(r"^(0[1-9]|1[0-2])/\d{4}$")


class Command(BaseCommand):
    help = (
        "Coleta transações do Cartão de Pagamento do Governo Federal (CPGF) "
        "do Portal da Transparência, por mês de extrato."
    )

    def add_arguments(self, parser):
        parser.add_argument("--mes-inicio", required=True,
                            help="Mês inicial do extrato, formato MM/AAAA.")
        parser.add_argument("--mes-fim", required=True,
                            help="Mês final do extrato, formato MM/AAAA.")
        parser.add_argument("--codigo-orgao",
                            help="Código SIAFI do órgão (filtro opcional).")
        parser.add_argument("--max-paginas", type=int, default=0,
                            help="Máximo de páginas; zero significa todas.")
        parser.add_argument("--limite-registros", type=int, default=0,
                            help="Máximo de transações; zero significa todas.")
        parser.add_argument("--pausa", type=float, default=0.3,
                            help="Pausa entre chamadas para respeitar a API.")
        parser.add_argument("--timeout", type=int, default=60)

    def handle(self, *args, **options):
        api_key = (
            os.getenv("NEXO_CGU_API_KEY")
            or getattr(settings, "PORTAL_TRANSPARENCIA_API_KEY", "")
        )
        if not api_key:
            raise CommandError(
                "Configure NEXO_CGU_API_KEY (chave gratuita do Portal da "
                "Transparência) antes da coleta."
            )
        for field in ("mes_inicio", "mes_fim"):
            if not MONTH_RE.match(options[field] or ""):
                raise CommandError(f"--{field.replace('_', '-')} deve estar no formato MM/AAAA.")
        if self._month_key(options["mes_inicio"]) > self._month_key(options["mes_fim"]):
            raise CommandError("--mes-inicio não pode ser posterior a --mes-fim.")
        if options["max_paginas"] < 0 or options["limite_registros"] < 0:
            raise CommandError("Limites não podem ser negativos.")
        if options["pausa"] < 0 or options["pausa"] > 30:
            raise CommandError("--pausa deve ficar entre 0 e 30 segundos.")
        if options["timeout"] < 5 or options["timeout"] > 300:
            raise CommandError("--timeout deve ficar entre 5 e 300 segundos.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Controladoria-Geral da União",
                "description": (
                    "Transações do Cartão de Pagamento do Governo Federal (CPGF) "
                    "publicadas pelo Portal da Transparência: portador, órgão, "
                    "estabelecimento, data e valor. Despesa documentada não é "
                    "indício de irregularidade."
                ),
                "base_url": f"{BASE_URL}/cartoes",
                "access_method": "api",
                "expected_frequency": "Conforme atualização e limites da CGU.",
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )
        seen = created = 0
        try:
            page = 1
            while True:
                params = {
                    "mesExtratoInicio": options["mes_inicio"],
                    "mesExtratoFim": options["mes_fim"],
                    "pagina": page,
                }
                if options["codigo_orgao"]:
                    params["codigoOrgao"] = options["codigo_orgao"]
                payload = self.get_json(params, api_key, options["timeout"], options["pausa"])
                if not isinstance(payload, list):
                    raise CommandError(f"Resposta inesperada da API de cartões, página {page}.")
                if not payload:
                    break
                for item in payload:
                    if not isinstance(item, dict):
                        continue
                    seen += 1
                    created += int(self.save_transaction(source, run, item, page))
                    if options["limite_registros"] and seen >= options["limite_registros"]:
                        break
                if options["limite_registros"] and seen >= options["limite_registros"]:
                    break
                if options["max_paginas"] and page >= options["max_paginas"]:
                    break
                page += 1

            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "records_seen", "records_created", "finished_at"])
            if mark_source_success is not None:
                mark_source_success(source, seen)
            elif seen > 0:
                source.last_success_at = timezone.now()
                source.status = Source.Status.ACTIVE
                source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"Cartão corporativo (CPGF): transações consultadas {seen}; "
                f"novas evidências {created}."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.records_seen = seen
            run.records_created = created
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na coleta do cartão corporativo: {exc}") from exc

    @staticmethod
    def _month_key(value):
        month, year = value.split("/")
        return (int(year), int(month))

    @staticmethod
    def get_json(params, api_key, timeout, pause):
        query = urllib.parse.urlencode(params)
        url = f"{BASE_URL}/cartoes?{query}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "chave-api-dados": api_key,
                "User-Agent": "NEXO/1.0 (public-data research)",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
            if pause:
                time.sleep(pause)
            if not raw:
                return []
            return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if pause:
                time.sleep(pause)
            if exc.code == 204:
                return []
            if exc.code in (401, 403):
                raise CommandError("A API recusou a chave. Verifique NEXO_CGU_API_KEY.") from exc
            if exc.code == 429:
                raise CommandError(
                    "Limite de requisições da API atingido (HTTP 429); aguarde antes de repetir."
                ) from exc
            raise CommandError(f"Portal da Transparência respondeu HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise CommandError(f"Falha de comunicação com a API de cartões: {exc}") from exc

    def save_transaction(self, source, run, item, page):
        portador = item.get("portador") or {}
        unidade = item.get("unidadeGestora") or {}
        orgao_vinculado = unidade.get("orgaoVinculado") or {}
        orgao_maximo = unidade.get("orgaoMaximo") or {}
        estabelecimento = item.get("estabelecimento") or {}
        tipo_cartao = item.get("tipoCartao") or {}
        record = {
            "id_transacao": str(item.get("id") or ""),
            "mes_extrato": item.get("mesExtrato") or "",
            "data_transacao": item.get("dataTransacao") or "",
            "valor_transacao": item.get("valorTransacao"),
            "tipo_cartao": tipo_cartao.get("descricao") or tipo_cartao.get("nome") or "",
            # CPF exatamente como publicado (mascarado pela API).
            "portador": {
                "nome": portador.get("nome") or "",
                "cpf_formatado": portador.get("cpfFormatado") or "",
            },
            "unidade_gestora": {
                "codigo": str(unidade.get("codigo") or ""),
                "nome": unidade.get("nome") or "",
            },
            "orgao_vinculado": {
                "codigo_siafi": str(orgao_vinculado.get("codigoSIAFI") or ""),
                "nome": orgao_vinculado.get("nome") or "",
                "sigla": orgao_vinculado.get("sigla") or "",
            },
            "orgao_maximo": {
                "codigo_siafi": str(orgao_maximo.get("codigoSIAFI") or ""),
                "nome": orgao_maximo.get("nome") or "",
                "sigla": orgao_maximo.get("sigla") or "",
            },
            "estabelecimento": {
                "nome": estabelecimento.get("nome") or "",
                "cnpj_formatado": estabelecimento.get("cnpjFormatado") or "",
            },
        }
        if not record["id_transacao"] and not record["portador"]["nome"]:
            return False
        evidence_document = {
            "record": record,
            "query_context": {"pagina": page},
            "source": "Portal da Transparência — API de Cartões (CPGF)",
            "hash_scope": (
                "JSON canônico dos campos públicos selecionados; CPF do portador "
                "somente como publicado (mascarado)."
            ),
            "interpretation": (
                "Transação de cartão corporativo documentada em fonte oficial; "
                "não é, por si só, indício de irregularidade."
            ),
        }
        canonical = json.dumps(
            evidence_document, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(canonical).hexdigest()

        with transaction.atomic():
            evidence, evidence_created = Evidence.objects.get_or_create(
                source=source,
                sha256=digest,
                defaults={
                    "ingestion_run": run,
                    "external_id": f"CPGF:{record['id_transacao']}" if record["id_transacao"] else "",
                    "source_url": f"{BASE_URL}/cartoes",
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {**evidence_document, "hash_algorithm": "SHA-256"},
                },
            )
            archive_evidence_payload(evidence, canonical)

            orgao = self._public_body(
                evidence,
                record["orgao_maximo"] or record["orgao_vinculado"],
            ) or self._public_body(evidence, record["orgao_vinculado"])
            holder = self._holder(evidence, record["portador"])
            if holder is not None and orgao is not None:
                relationship, _ = Relationship.objects.get_or_create(
                    source_entity=holder,
                    target_entity=orgao,
                    relationship_type="portador_cartao_corporativo",
                    valid_from=self._parse_date(record["data_transacao"]),
                    defaults={
                        "description": (
                            "Portador de cartão corporativo (CPGF) conforme transação "
                            f"publicada; extrato {record['mes_extrato'] or 'não informado'}, "
                            f"valor R$ {record['valor_transacao']}. Despesa documentada, "
                            "sem juízo de irregularidade."
                        ),
                        "status": Relationship.Status.OBSERVED,
                    },
                )
                relationship.evidence.add(evidence)
        return evidence_created

    @staticmethod
    def _public_body(evidence, orgao):
        code = (orgao or {}).get("codigo_siafi") or ""
        name = (orgao or {}).get("nome") or ""
        if not code or not name:
            return None
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.OFFICIAL,
            value=code,
            issuer="Portal da Transparência — Código SIAFI de órgão",
            entity__entity_type=Entity.Type.PUBLIC_BODY,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            raise CommandError(f"Código SIAFI de órgão duplicado: {code}.")
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=Entity.Type.PUBLIC_BODY,
                name=name,
                description="Órgão identificado em transações do cartão corporativo (CPGF).",
            )
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=code,
                issuer="Portal da Transparência — Código SIAFI de órgão",
                source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity

    @staticmethod
    def _holder(evidence, portador):
        name = (portador or {}).get("nome") or ""
        masked_cpf = (portador or {}).get("cpf_formatado") or ""
        if not name:
            return None
        # Identidade cautelosa: nome + CPF mascarado como publicado; sem
        # consolidação automática com outras bases.
        identifier_value = f"{name}|{masked_cpf}" if masked_cpf else name
        matches = list(EntityIdentifier.objects.filter(
            identifier_type=EntityIdentifier.Type.OFFICIAL,
            value=identifier_value,
            issuer="Portal da Transparência — Portador CPGF (CPF mascarado)",
            entity__entity_type=Entity.Type.PERSON,
        ).select_related("entity")[:2])
        if len(matches) > 1:
            raise CommandError(f"Portador CPGF duplicado: {identifier_value}.")
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=Entity.Type.PERSON,
                name=name,
                description=(
                    "Portador de cartão corporativo (CPGF) conforme Portal da "
                    "Transparência; CPF apenas mascarado, como publicado."
                ),
            )
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=identifier_value,
                issuer="Portal da Transparência — Portador CPGF (CPF mascarado)",
                source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity

    @staticmethod
    def _parse_date(value):
        if not value:
            return None
        for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(value)[:10], pattern).date()
            except ValueError:
                continue
        return None
