import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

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
    PublicRole,
    Relationship,
    Source,
)


BASE_URL = "https://api.portaldatransparencia.gov.br/api-de-dados"
SOURCE_NAME = "Portal da Transparência — Servidores do Poder Executivo Federal"
CONNECTOR_VERSION = "1.0.0"

CARGO_FIELDS = (
    "cargo", "classeCargo", "padraoCargo", "nivelCargo",
    "dataIngressoCargo", "dataIngressoServicoPublico",
    "orgaoSuperiorLotacao", "orgaoLotacao", "uorgLotacao",
    "orgaoSuperiorExercicio", "orgaoExercicio", "uorgExercicio",
    "ufExercicio", "situacaoServidor", "regimeJuridico",
    "formaIngresso", "jornadaTrabalho",
)
FUNCTION_FIELDS = (
    "funcao", "atividade", "opcaoFuncao", "dataIngressoFuncao",
    "dataIngressoOrgao", "orgaoSuperiorLotacao", "orgaoLotacao",
    "uorgLotacao", "orgaoSuperiorExercicio", "orgaoExercicio",
    "uorgExercicio", "ufExercicio", "situacaoServidor",
    "regimeJuridico", "jornadaTrabalho",
)
MILITARY_FIELDS = (
    "cargo", "orgaoSuperior", "orgao", "dataIngressoOrgao",
    "situacaoServidor", "regimeJuridico",
)


class Command(BaseCommand):
    help = (
        "Importa vínculos funcionais públicos do Poder Executivo Federal "
        "por órgão SIAPE, preservando somente campos necessários ao vínculo."
    )

    def add_arguments(self, parser):
        parser.add_argument("--orgao", help="Código SIAPE de um órgão específico.")
        parser.add_argument("--todos-orgaos", action="store_true")
        parser.add_argument("--limite-orgaos", type=int, default=10,
                            help="Máximo de órgãos; zero significa todos.")
        parser.add_argument("--max-paginas", type=int, default=0,
                            help="Máximo de páginas por consulta; zero significa todas.")
        parser.add_argument("--limite-registros", type=int, default=0,
                            help="Máximo global de servidores; zero significa todos.")
        parser.add_argument("--vinculo", choices=["lotacao", "exercicio", "ambos"], default="ambos")
        parser.add_argument("--pausa", type=float, default=0.3,
                            help="Pausa entre chamadas para respeitar a API.")
        parser.add_argument("--timeout", type=int, default=60)

    def handle(self, *args, **options):
        api_key = getattr(settings, "PORTAL_TRANSPARENCIA_API_KEY", "")
        if not api_key:
            raise CommandError(
                "Configure PORTAL_TRANSPARENCIA_API_KEY em backend/.env antes da coleta."
            )
        if bool(options["orgao"]) == bool(options["todos_orgaos"]):
            raise CommandError("Informe exatamente uma opção: --orgao CODIGO ou --todos-orgaos.")
        if options["limite_orgaos"] < 0 or options["max_paginas"] < 0 or options["limite_registros"] < 0:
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
                    "Cadastro de servidores do Poder Executivo Federal, com fichas de "
                    "cargo efetivo, função e vínculo militar publicadas pelo Portal da Transparência."
                ),
                "base_url": BASE_URL,
                "access_method": "rest_api",
                "expected_frequency": "Conforme atualização do Portal da Transparência.",
                "status": Source.Status.ACTIVE,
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
            if options["orgao"]:
                organizations = [{"codigo": options["orgao"], "descricao": ""}]
            else:
                organizations = self.fetch_organizations(
                    api_key, options["timeout"], options["pausa"],
                )
                if options["limite_orgaos"]:
                    organizations = organizations[:options["limite_orgaos"]]
            if not organizations:
                raise CommandError("A API não retornou órgãos SIAPE para consulta.")

            modes = (
                ["orgaoServidorLotacao", "orgaoServidorExercicio"]
                if options["vinculo"] == "ambos"
                else (["orgaoServidorLotacao"] if options["vinculo"] == "lotacao"
                      else ["orgaoServidorExercicio"])
            )
            stop = False
            for organization in organizations:
                code = str(organization.get("codigo") or "").strip()
                if not code:
                    continue
                for mode in modes:
                    page = 1
                    while True:
                        payload = self.get_json(
                            "/servidores",
                            {"pagina": page, mode: code},
                            api_key,
                            options["timeout"],
                            options["pausa"],
                        )
                        if not isinstance(payload, list):
                            raise CommandError(
                                f"Resposta inesperada ao consultar órgão SIAPE {code}, página {page}."
                            )
                        if not payload:
                            break
                        for item in payload:
                            seen += 1
                            created += int(self.save_server(
                                source, run, item,
                                {"codigo_orgao": code, "filtro_orgao": mode, "pagina": page},
                            ))
                            if options["limite_registros"] and seen >= options["limite_registros"]:
                                stop = True
                                break
                        if stop or (options["max_paginas"] and page >= options["max_paginas"]):
                            break
                        page += 1
                    if stop:
                        break
                if stop:
                    break

            run.status = IngestionRun.Status.SUCCEEDED
            run.records_seen = seen
            run.records_created = created
            run.finished_at = timezone.now()
            run.save(update_fields=[
                "status", "records_seen", "records_created", "finished_at",
            ])
            if seen > 0:
                source.last_success_at = timezone.now()
                source.status = Source.Status.ACTIVE
                source.save(update_fields=["last_success_at", "status"])
            elif source.last_success_at is None:
                # A successful HTTP response with zero rows is not a positive
                # validation of the source connector.
                source.status = Source.Status.PREPARATION
                source.save(update_fields=["status"])
            self.stdout.write(self.style.SUCCESS(
                f"Servidores federais: registros consultados {seen}; novas evidências {created}; "
                f"órgãos processados {len(organizations)}."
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
            raise CommandError(f"Falha na coleta de servidores federais: {exc}") from exc

    def fetch_organizations(self, api_key, timeout, pause):
        organizations = []
        page = 1
        while True:
            payload = self.get_json(
                "/orgaos-siape", {"pagina": page}, api_key, timeout, pause,
            )
            if not isinstance(payload, list):
                raise CommandError("Resposta inesperada ao consultar órgãos SIAPE.")
            if not payload:
                break
            organizations.extend(
                item for item in payload
                if isinstance(item, dict) and item.get("codigo")
            )
            page += 1
        unique = {}
        for item in organizations:
            unique[str(item["codigo"])] = item
        return list(unique.values())

    @staticmethod
    def get_json(path, params, api_key, timeout, pause):
        query = urllib.parse.urlencode(params)
        url = f"{BASE_URL}{path}?{query}"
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
                raise CommandError(
                    "A API recusou a chave. Verifique PORTAL_TRANSPARENCIA_API_KEY."
                ) from exc
            if exc.code == 429:
                raise CommandError(
                    "Limite de requisições da API atingido (HTTP 429); aguarde antes de repetir."
                ) from exc
            raise CommandError(f"Portal da Transparência respondeu HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise CommandError(f"Falha de comunicação com a API de servidores: {exc}") from exc

    def save_server(self, source, run, payload, query_context):
        server = payload.get("servidor") or {}
        person_data = server.get("pessoa") or {}
        server_id = server.get("idServidorAposentadoPensionista") or server.get("id")
        name = person_data.get("nome")
        if not server_id or not name:
            return False

        lotacao = server.get("orgaoServidorLotacao") or {}
        exercicio = server.get("orgaoServidorExercicio") or {}
        function = server.get("funcao") or {}
        record = {
            "id_servidor": str(server_id),
            "nome": str(name),
            "situacao": server.get("situacao") or "",
            "tipo_servidor": server.get("tipoServidor") or "",
            "orgao_lotacao": self.select_org_fields(lotacao),
            "orgao_exercicio": self.select_org_fields(exercicio),
            "estado_exercicio": self.select_state_fields(server.get("estadoExercicio") or {}),
            "funcao_atual": {
                key: function.get(key)
                for key in ("codigoFuncaoCargo", "descricaoFuncaoCargo")
                if function.get(key) is not None
            },
            "fichas_cargo_efetivo": [
                self.select_fields(item, CARGO_FIELDS)
                for item in (payload.get("fichasCargoEfetivo") or [])
                if isinstance(item, dict)
            ],
            "fichas_funcao": [
                self.select_fields(item, FUNCTION_FIELDS)
                for item in (payload.get("fichasFuncao") or [])
                if isinstance(item, dict)
            ],
            "fichas_militar": [
                self.select_fields(item, MILITARY_FIELDS)
                for item in (payload.get("fichasMilitar") or [])
                if isinstance(item, dict)
            ],
        }
        evidence_document = {
            "record": record,
            "query_context": query_context,
            "source": "Portal da Transparência — API de Servidores",
            "hash_scope": "JSON canônico dos campos funcionais selecionados; sem CPF, remuneração ou dados de familiares.",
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
                    "external_id": f"SIAPE:{server_id}",
                    "source_url": f"{BASE_URL}/servidores",
                    "collected_at": timezone.now(),
                    "mime_type": "application/json",
                    "byte_size": len(canonical),
                    "metadata": {
                        **evidence_document,
                        "hash_algorithm": "SHA-256",
                    },
                },
            )
            archive_evidence_payload(evidence, canonical)
            identifier_value = str(server_id)
            matches = list(
                EntityIdentifier.objects.filter(
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=identifier_value,
                    issuer="Portal da Transparência — SIAPE",
                    entity__entity_type=Entity.Type.PERSON,
                ).select_related("entity")[:2]
            )
            if len(matches) > 1:
                raise CommandError(f"Identificador SIAPE duplicado: {identifier_value}.")
            if matches:
                person = matches[0].entity
            else:
                person = Entity.objects.create(
                    entity_type=Entity.Type.PERSON,
                    name=str(name),
                    description="Pessoa registrada no cadastro de servidores do Poder Executivo Federal.",
                )
                EntityIdentifier.objects.create(
                    entity=person,
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=identifier_value,
                    issuer="Portal da Transparência — SIAPE",
                    source_evidence=evidence,
                )
            person.source_evidence.add(evidence)

            for ficha in record["fichas_cargo_efetivo"]:
                self.link_role(person, evidence, ficha, "ocupa_cargo_efetivo", "cargo", exercicio or lotacao)
            for ficha in record["fichas_funcao"]:
                self.link_role(person, evidence, ficha, "exerce_funcao", "funcao", exercicio or lotacao)
            for ficha in record["fichas_militar"]:
                self.link_role(person, evidence, ficha, "vinculo_militar", "cargo", exercicio or lotacao)
        return evidence_created

    @staticmethod
    def select_fields(item, fields):
        return {key: str(item.get(key) or "").strip() for key in fields if item.get(key) is not None}

    @staticmethod
    def select_org_fields(item):
        return {
            key: str(item.get(key) or "").strip()
            for key in ("codigo", "nome", "sigla", "codigoOrgaoVinculado", "nomeOrgaoVinculado")
            if item.get(key) is not None
        }

    @staticmethod
    def select_state_fields(item):
        return {
            key: str(item.get(key) or "").strip()
            for key in ("sigla", "nome")
            if item.get(key) is not None
        }

    def link_role(self, person, evidence, ficha, relationship_type, role_field, organization_data=None):
        role_name = ficha.get(role_field) or ""
        if not role_name:
            return
        organization_entity = None
        organization_data = organization_data or {}
        organization_code = str(organization_data.get("codigo") or "").strip()
        organization_name = str(organization_data.get("nome") or "").strip()
        if organization_code and organization_name:
            matches = list(EntityIdentifier.objects.filter(
                identifier_type=EntityIdentifier.Type.OFFICIAL,
                value=organization_code,
                issuer="Portal da Transparência — Código SIAPE de órgão",
                entity__entity_type=Entity.Type.PUBLIC_BODY,
            ).select_related("entity")[:2])
            if len(matches) > 1:
                raise CommandError(f"Código SIAPE de órgão duplicado: {organization_code}.")
            if matches:
                organization_entity = matches[0].entity
            else:
                organization_entity = Entity.objects.create(
                    entity_type=Entity.Type.PUBLIC_BODY,
                    name=organization_name,
                    description="Órgão identificado no cadastro oficial de servidores do Poder Executivo Federal.",
                )
                EntityIdentifier.objects.create(
                    entity=organization_entity,
                    identifier_type=EntityIdentifier.Type.OFFICIAL,
                    value=organization_code,
                    issuer="Portal da Transparência — Código SIAPE de órgão",
                    source_evidence=evidence,
                )
            organization_entity.source_evidence.add(evidence)
        organization = (
            ficha.get("orgaoExercicio")
            or ficha.get("orgaoLotacao")
            or ficha.get("orgao")
            or ""
        )
        if not organization:
            organization = (
                ficha.get("orgaoServidorExercicio")
                or ficha.get("orgaoServidorLotacao")
                or ""
            )
        position_name = f"{role_name} — {organization or 'Órgão não informado'}"
        position, _ = Entity.objects.get_or_create(
            entity_type=Entity.Type.OTHER,
            name=position_name,
            defaults={
                "description": (
                    "Representação de cargo/função constante em ficha funcional oficial; "
                    "a ficha e seu período de vigência devem ser consultados como evidência."
                ),
            },
        )
        start_value = (
            ficha.get("dataIngressoCargo")
            or ficha.get("dataIngressoFuncao")
            or ficha.get("dataIngressoOrgao")
            or ""
        )
        relationship, _ = Relationship.objects.get_or_create(
            source_entity=person,
            target_entity=position,
            relationship_type=relationship_type,
            valid_from=self.parse_date(start_value),
            defaults={
                "description": (
                    f"Situação publicada: {ficha.get('situacaoServidor') or 'não informada'}; "
                    f"regime jurídico: {ficha.get('regimeJuridico') or 'não informado'}; "
                    f"data de ingresso informada: {start_value or 'não informada'}."
                ),
                "status": Relationship.Status.OBSERVED,
            },
        )
        relationship.evidence.add(evidence)

        category = {
            "ocupa_cargo_efetivo": PublicRole.Category.CAREER_POSITION,
            "exerce_funcao": PublicRole.Category.PUBLIC_FUNCTION,
            "vinculo_militar": PublicRole.Category.MILITARY_LINK,
        }[relationship_type]
        end_value = (
            ficha.get("dataFimCargo")
            or ficha.get("dataFimFuncao")
            or ficha.get("dataFimOrgao")
            or ""
        )
        public_role, _ = PublicRole.objects.get_or_create(
            person=person,
            organization=organization_entity,
            role_name=role_name,
            category=category,
            valid_from=self.parse_date(start_value),
            valid_to=self.parse_date(end_value),
            defaults={
                "primary_evidence": evidence,
                "appointment_type": (
                    ficha.get("regimeJuridico")
                    or ficha.get("formaIngresso")
                    or ficha.get("nivelCargo")
                    or ""
                ),
                "metadata": {
                    "relationship_type": relationship_type,
                    "situation": ficha.get("situacaoServidor") or "",
                    "source_record_id": str(person.identifiers.filter(
                        issuer="Portal da Transparência — SIAPE"
                    ).values_list("value", flat=True).first() or ""),
                    "interpretation": "Vínculo funcional conforme ficha pública; conferir período e órgão na evidência original.",
                },
            },
        )
        public_role.evidence.add(evidence)

    @staticmethod
    def parse_date(value):
        if not value:
            return None
        for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(str(value), pattern).date()
            except ValueError:
                continue
        return None
