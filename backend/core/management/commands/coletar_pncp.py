
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from datetime import datetime, timezone as datetime_timezone

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.source_activation import mark_source_success
from core.models import Entity, EntityIdentifier, Evidence, IngestionRun, Relationship, Source


SOURCE_NAME = "Portal Nacional de Contratações Públicas (PNCP)"
SOURCE_URL = "https://pncp.gov.br/api/consulta/v1/contratos"
CONNECTOR_VERSION = "0.1.0"


class Command(BaseCommand):
    help = "Coleta contratos públicos da API de consulta do PNCP."

    def add_arguments(self, parser):
        parser.add_argument("--data-inicial", required=True)
        parser.add_argument("--data-final", required=True)
        parser.add_argument("--pagina-inicial", type=int, default=1)
        parser.add_argument("--max-paginas", type=int, default=1)
        parser.add_argument("--tamanho-pagina", type=int, default=10)

    def handle(self, *args, **options):
        data_inicial = options["data_inicial"]
        data_final = options["data_final"]
        pagina_inicial = options["pagina_inicial"]
        max_paginas = options["max_paginas"]
        tamanho_pagina = options["tamanho_pagina"]

        self.validar_argumentos(
            data_inicial,
            data_final,
            pagina_inicial,
            max_paginas,
            tamanho_pagina,
        )

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Governo Federal",
                "description": (
                    "Dados públicos de contratos disponibilizados "
                    "pelo Portal Nacional de Contratações Públicas."
                ),
                "base_url": "https://pncp.gov.br",
                "access_method": "api",
                "expected_frequency": "Sob demanda",
            },
        )

        run = IngestionRun.objects.create(
            source=source,
            status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(),
            connector_version=CONNECTOR_VERSION,
        )

        total_recebido = 0
        total_criado = 0

        try:
            for pagina in range(
                pagina_inicial,
                pagina_inicial + max_paginas,
            ):
                registros = self.consultar_pagina(
                    data_inicial,
                    data_final,
                    pagina,
                    tamanho_pagina,
                )

                if not registros:
                    self.stdout.write(
                        self.style.WARNING(
                            f"Página {pagina} sem registros."
                        )
                    )
                    break

                total_recebido += len(registros)

                criados = self.salvar_evidencias(
                    source,
                    run,
                    registros,
                    pagina,
                    data_inicial,
                    data_final,
                )

                total_criado += criados

                self.stdout.write(
                    f"Página {pagina}: "
                    f"{len(registros)} recebidos, "
                    f"{criados} evidências novas."
                )

                time.sleep(0.3)

            run.records_seen = total_recebido
            run.records_created = total_criado
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(
                update_fields=[
                    "records_seen",
                    "records_created",
                    "status",
                    "finished_at",
                ]
            )

            mark_source_success(source, total_recebido)

            self.stdout.write(
                self.style.SUCCESS(
                    f"Coleta concluída. "
                    f"Recebidos: {total_recebido}. "
                    f"Novos: {total_criado}."
                )
            )

        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.records_seen = total_recebido
            run.records_created = total_criado
            run.save()

            raise CommandError(
                f"Falha na coleta PNCP. Execução registrada: {exc}"
            ) from exc

    def validar_argumentos(
        self,
        data_inicial,
        data_final,
        pagina_inicial,
        max_paginas,
        tamanho_pagina,
    ):
        try:
            inicio = datetime.strptime(data_inicial, "%Y%m%d").date()
            fim = datetime.strptime(data_final, "%Y%m%d").date()
        except ValueError as exc:
            raise CommandError(
                "Datas devem usar o formato AAAAMMDD."
            ) from exc

        if inicio > fim:
            raise CommandError(
                "A data inicial não pode ser posterior à data final."
            )

        if pagina_inicial < 1:
            raise CommandError("A página inicial deve ser maior que zero.")

        if max_paginas < 1 or max_paginas > 10:
            raise CommandError(
                "Nesta versão, --max-paginas deve ficar entre 1 e 10."
            )

        if tamanho_pagina < 10 or tamanho_pagina > 500:
            raise CommandError(
                "O tamanho da página deve ficar entre 10 e 500."
            )

    def consultar_pagina(
        self,
        data_inicial,
        data_final,
        pagina,
        tamanho_pagina,
    ):
        parametros = urllib.parse.urlencode(
            {
                "dataInicial": data_inicial,
                "dataFinal": data_final,
                "pagina": pagina,
                "tamanhoPagina": tamanho_pagina,
            }
        )

        url = f"{SOURCE_URL}?{parametros}"

        requisicao = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "NEXO-Inteligencia-Investigativa/0.1.0",
            },
            method="GET",
        )

        try:
            with urllib.request.urlopen(
                requisicao,
                timeout=30,
            ) as resposta:
                conteudo = resposta.read()

        except urllib.error.HTTPError as exc:
            raise CommandError(
                f"PNCP respondeu HTTP {exc.code}."
            ) from exc

        except urllib.error.URLError as exc:
            raise CommandError(
                f"Não foi possível acessar o PNCP: {exc.reason}"
            ) from exc

        try:
            payload = json.loads(conteudo.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError(
                "A resposta do PNCP não contém JSON UTF-8 válido."
            ) from exc

        if not isinstance(payload, dict):
            raise CommandError("Formato inesperado na resposta do PNCP.")

        registros = payload.get("data")

        if not isinstance(registros, list):
            raise CommandError(
                "A resposta do PNCP não contém uma lista válida em 'data'."
            )

        return registros

    def salvar_evidencias(
        self,
        source,
        run,
        registros,
        pagina,
        data_inicial,
        data_final,
    ):
        criados = 0

        for registro in registros:
            conteudo_original = json.dumps(
                registro,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")

            hash_sha256 = hashlib.sha256(
                conteudo_original
            ).hexdigest()

            numero_controle = registro.get("numeroControlePNCP", "")

            external_id = (
                str(numero_controle)
                if numero_controle
                else hash_sha256
            )

            publicado_em = self.interpretar_data(
                registro.get("dataPublicacaoPncp")
            )

            metadata = {
                "record": registro,
                "pagination": {
                    "page": pagina,
                    "page_size": len(registros),
                    "date_start": data_inicial,
                    "date_end": data_final,
                },
                "connector_version": CONNECTOR_VERSION,
                "content_encoding": "UTF-8",
                "hash_algorithm": "SHA-256",
            }

            with transaction.atomic():
                evidence, created = Evidence.objects.get_or_create(
                    source=source,
                    sha256=hash_sha256,
                    defaults={
                        "ingestion_run": run,
                        "external_id": external_id,
                        "source_url": SOURCE_URL,
                        "collected_at": timezone.now(),
                        "source_published_at": publicado_em,
                        "mime_type": "application/json",
                        "byte_size": len(conteudo_original),
                        "storage_key": "",
                        "metadata": metadata,
                    },
                )

            archive_evidence_payload(evidence, conteudo_original)
            self.link_contract_entities(evidence, registro)
            if created:
                criados += 1

        return criados

    @staticmethod
    def normalize_cnpj(value):
        normalized = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
        return normalized if re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", normalized) else ""

    @staticmethod
    def resolve_entity(entity_type, name, identifier_type, identifier_value, issuer, evidence):
        matches = list(
            EntityIdentifier.objects.filter(
                identifier_type=identifier_type,
                value=identifier_value,
                issuer=issuer,
                entity__entity_type=entity_type,
            ).select_related("entity")[:2]
        )
        if len(matches) > 1:
            return None
        if matches:
            entity = matches[0].entity
        else:
            entity = Entity.objects.create(
                entity_type=entity_type,
                name=str(name or identifier_value)[:300],
                description="Entidade identificada em registro público do PNCP; consulte a evidência vinculada.",
            )
            EntityIdentifier.objects.create(
                entity=entity,
                identifier_type=identifier_type,
                value=identifier_value,
                issuer=issuer,
                source_evidence=evidence,
            )
        entity.source_evidence.add(evidence)
        return entity

    @staticmethod
    def link_relationship(source_entity, target_entity, relationship_type, evidence, description):
        if source_entity is None or target_entity is None or source_entity.pk == target_entity.pk:
            return None
        relationship, _ = Relationship.objects.get_or_create(
            source_entity=source_entity,
            target_entity=target_entity,
            relationship_type=relationship_type,
            defaults={
                "description": description,
                "status": Relationship.Status.OBSERVED,
            },
        )
        relationship.evidence.add(evidence)
        return relationship

    def link_contract_entities(self, evidence, record):
        """Create only relationships explicitly stated by a PNCP contract record."""
        if not isinstance(record, dict) or str(record.get("tipoPessoa") or "").upper() != "PJ":
            return

        supplier_cnpj = self.normalize_cnpj(record.get("niFornecedor"))
        agency_data = record.get("orgaoEntidade") or {}
        if not isinstance(agency_data, dict):
            return
        agency_cnpj = self.normalize_cnpj(agency_data.get("cnpj"))
        control_number = str(record.get("numeroControlePNCP") or "").strip()
        if not supplier_cnpj or not agency_cnpj or not control_number:
            return

        with transaction.atomic():
            supplier = self.resolve_entity(
                Entity.Type.COMPANY,
                record.get("nomeRazaoSocialFornecedor") or supplier_cnpj,
                EntityIdentifier.Type.CNPJ,
                supplier_cnpj,
                "PNCP",
                evidence,
            )
            agency = self.resolve_entity(
                Entity.Type.PUBLIC_BODY,
                agency_data.get("razaoSocial") or agency_cnpj,
                EntityIdentifier.Type.CNPJ,
                agency_cnpj,
                "PNCP",
                evidence,
            )
            contract = self.resolve_entity(
                Entity.Type.CONTRACT,
                f"Contrato PNCP {control_number}",
                EntityIdentifier.Type.OFFICIAL,
                control_number,
                "PNCP — Número de Controle",
                evidence,
            )
            if not supplier or not agency or not contract:
                return

            self.link_relationship(
                supplier,
                contract,
                "fornecedor_em",
                evidence,
                "Fornecedor pessoa jurídica identificado no registro do contrato publicado pelo PNCP.",
            )
            self.link_relationship(
                agency,
                contract,
                "orgao_contratante_de",
                evidence,
                "Órgão contratante identificado no registro do contrato publicado pelo PNCP.",
            )

    def interpretar_data(self, valor):
        if not valor:
            return None

        try:
            data = datetime.fromisoformat(
                str(valor).replace("Z", "+00:00")
            )

            if data.tzinfo is None:
                data = data.replace(tzinfo=datetime_timezone.utc)

            return data
        except ValueError:
            return None

# Coleta tolerante a falha de fonte: ver workflow live-public-sources.

# Coleta reordenada: fontes rapidas antes do TCE-RJ.

# Coleta tolerante a falha em todas as fontes.
