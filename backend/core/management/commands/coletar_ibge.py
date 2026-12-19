import hashlib
import json
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.models import Evidence, IngestionRun, Municipality, Source, State


BASE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades"
SOURCE_NAME = "IBGE — Divisão territorial brasileira"
CONNECTOR_VERSION = "1.1.0"


class Command(BaseCommand):
    help = "Importa estados e municípios da API oficial de localidades do IBGE."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=int, default=45)

    def handle(self, *args, **options):
        timeout = options["timeout"]
        if timeout < 5 or timeout > 180:
            raise CommandError("--timeout deve ficar entre 5 e 180 segundos.")

        source, _ = Source.objects.get_or_create(
            name=SOURCE_NAME,
            defaults={
                "publisher": "Instituto Brasileiro de Geografia e Estatística",
                "description": "Catálogo oficial de unidades da federação e municípios.",
                "base_url": BASE_URL,
                "access_method": "api",
                "expected_frequency": "Sob demanda; revisar periodicamente",
                "status": Source.Status.PREPARATION,
            },
        )
        run = IngestionRun.objects.create(
            source=source, status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(), connector_version=CONNECTOR_VERSION,
        )
        try:
            states_payload = self.fetch_json(f"{BASE_URL}/estados", timeout)
            municipalities_payload = self.fetch_json(f"{BASE_URL}/municipios", timeout)
            if not isinstance(states_payload, list) or len(states_payload) != 27:
                count = len(states_payload) if isinstance(states_payload, list) else "formato inválido"
                raise CommandError(f"Resposta inesperada do IBGE: esperados 27 estados/DF, recebidos {count}.")
            if not isinstance(municipalities_payload, list) or len(municipalities_payload) < 5000:
                raise CommandError("Resposta inesperada do IBGE: lista de municípios ausente ou incompleta.")

            collected_at = timezone.now()
            state_objects = [
                State(
                    ibge_id=item["id"],
                    name=item["nome"],
                    abbreviation=item["sigla"],
                    region=(item.get("regiao") or {}).get("nome", ""),
                )
                for item in states_payload
            ]
            with transaction.atomic():
                State.objects.bulk_create(
                    state_objects,
                    batch_size=100,
                    update_conflicts=True,
                    update_fields=["name", "abbreviation", "region"],
                    unique_fields=["ibge_id"],
                )
                states_by_ibge = {
                    state.ibge_id: state
                    for state in State.objects.filter(ibge_id__in=[item["id"] for item in states_payload])
                }
                municipality_objects = []
                evidence_objects = []
                for item in municipalities_payload:
                    uf_id, intermediate, immediate = self.extract_geography(item)
                    state = states_by_ibge.get(uf_id)
                    if state is None:
                        raise CommandError(f"Município {item.get('nome')} sem UF reconhecida no retorno do IBGE.")
                    municipality_objects.append(Municipality(
                        ibge_id=item["id"],
                        name=item["nome"],
                        state=state,
                        intermediate_region=intermediate,
                        immediate_region=immediate,
                    ))
                    evidence_objects.append(self.build_evidence(source, run, f"MUN:{item['id']}", item, f"{BASE_URL}/municipios", collected_at))

                for item in states_payload:
                    evidence_objects.append(self.build_evidence(source, run, f"UF:{item['id']}", item, f"{BASE_URL}/estados", collected_at))

                Municipality.objects.bulk_create(
                    municipality_objects,
                    batch_size=500,
                    update_conflicts=True,
                    update_fields=["name", "state", "intermediate_region", "immediate_region"],
                    unique_fields=["ibge_id"],
                )

                hashes = [item.sha256 for item in evidence_objects]
                existing_hashes = set(
                    Evidence.objects.filter(source=source, sha256__in=hashes)
                    .values_list("sha256", flat=True)
                )
                new_evidence = [item for item in evidence_objects if item.sha256 not in existing_hashes]
                Evidence.objects.bulk_create(new_evidence, batch_size=500, ignore_conflicts=True)

            run.records_seen = len(states_payload) + len(municipalities_payload)
            run.records_created = len(new_evidence)
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"IBGE importado. UFs: {len(states_payload)}; municípios: {len(municipalities_payload)}; "
                f"novas evidências: {len(new_evidence)}."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "error_summary", "finished_at"])
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na importação territorial do IBGE: {exc}") from exc

    def build_evidence(self, source, run, external_id, payload, url, collected_at):
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        return Evidence(
            source=source,
            ingestion_run=run,
            external_id=external_id,
            source_url=url,
            collected_at=collected_at,
            sha256=digest,
            mime_type="application/json",
            byte_size=len(raw),
            storage_key=f"postgres-jsonb:{digest}",
            metadata={
                "record": payload,
                "connector_version": CONNECTOR_VERSION,
                "hash_algorithm": "SHA-256",
                "hash_scope": "JSON canônico do registro retornado pela API; não representa bytes HTTP originais.",
                "_archive": {
                    "backend": "postgres-jsonb",
                    "sha256": digest,
                    "byte_size": len(raw),
                    "mime_type": "application/json",
                },
            },
        )

    def fetch_json(self, url, timeout):
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "NEXO/1.0 (+public-data research)"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8-sig"))
        except urllib.error.HTTPError as exc:
            raise CommandError(f"IBGE respondeu HTTP {exc.code} em {url}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise CommandError(f"Falha de conexão com IBGE: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CommandError("O IBGE retornou conteúdo que não é JSON UTF-8 válido.") from exc

    def extract_geography(self, item):
        immediate = item.get("regiao-imediata") or {}
        intermediate = immediate.get("regiao-intermediaria") or {}
        uf = intermediate.get("UF") or {}
        if not uf:
            micro = item.get("microrregiao") or {}
            meso = micro.get("mesorregiao") or {}
            uf = meso.get("UF") or {}
        if not uf.get("id"):
            raise CommandError(f"Não foi possível identificar a UF do município IBGE {item.get('id')}.")
        return uf["id"], intermediate.get("nome", ""), immediate.get("nome", "")
