import hashlib
import json
import urllib.error
import urllib.request

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.evidence_storage import archive_evidence_payload
from core.models import Evidence, IngestionRun, Municipality, Source, State


BASE_URL = "https://servicodados.ibge.gov.br/api/v1/localidades"
SOURCE_NAME = "IBGE — Divisão territorial brasileira"
CONNECTOR_VERSION = "1.0.0"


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
                "status": Source.Status.ACTIVE,
            },
        )
        run = IngestionRun.objects.create(
            source=source, status=IngestionRun.Status.RUNNING,
            started_at=timezone.now(), connector_version=CONNECTOR_VERSION,
        )
        seen = evidence_created = 0
        try:
            states = self.fetch_json(f"{BASE_URL}/estados", timeout)
            municipalities = self.fetch_json(f"{BASE_URL}/municipios", timeout)
            if not isinstance(states, list) or len(states) != 27:
                count = len(states) if isinstance(states, list) else "formato inválido"
                raise CommandError(f"Resposta inesperada do IBGE: esperados 27 estados/DF, recebidos {count}.")
            if not isinstance(municipalities, list) or len(municipalities) < 5000:
                raise CommandError("Resposta inesperada do IBGE: lista de municípios ausente ou incompleta.")

            state_by_ibge = {}
            with transaction.atomic():
                for item in states:
                    region = item.get("regiao") or {}
                    state, _ = State.objects.update_or_create(
                        ibge_id=item["id"],
                        defaults={
                            "name": item["nome"],
                            "abbreviation": item["sigla"],
                            "region": region.get("nome", ""),
                        },
                    )
                    state_by_ibge[state.ibge_id] = state
                    seen += 1
                    evidence_created += int(self.save_evidence(
                        source, run, f"UF:{item['id']}", item, f"{BASE_URL}/estados"
                    ))

                for item in municipalities:
                    uf_id, intermediate, immediate = self.extract_geography(item)
                    state = state_by_ibge.get(uf_id)
                    if state is None:
                        raise CommandError(f"Município {item.get('nome')} sem UF reconhecida no retorno do IBGE.")
                    Municipality.objects.update_or_create(
                        ibge_id=item["id"],
                        defaults={
                            "name": item["nome"],
                            "state": state,
                            "intermediate_region": intermediate,
                            "immediate_region": immediate,
                        },
                    )
                    seen += 1
                    evidence_created += int(self.save_evidence(
                        source, run, f"MUN:{item['id']}", item, f"{BASE_URL}/municipios"
                    ))

            run.records_seen = seen
            run.records_created = evidence_created
            run.status = IngestionRun.Status.SUCCEEDED
            run.finished_at = timezone.now()
            run.save(update_fields=["records_seen", "records_created", "status", "finished_at"])
            source.last_success_at = timezone.now()
            source.status = Source.Status.ACTIVE
            source.save(update_fields=["last_success_at", "status"])
            self.stdout.write(self.style.SUCCESS(
                f"IBGE importado. UFs: {len(states)}; municípios: {len(municipalities)}; "
                f"novas evidências: {evidence_created}."
            ))
        except Exception as exc:
            run.status = IngestionRun.Status.FAILED
            run.error_summary = str(exc)[:4000]
            run.finished_at = timezone.now()
            run.records_seen = seen
            run.records_created = evidence_created
            run.save()
            if isinstance(exc, CommandError):
                raise
            raise CommandError(f"Falha na importação territorial do IBGE: {exc}") from exc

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

    def save_evidence(self, source, run, external_id, payload, url):
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        evidence, created = Evidence.objects.get_or_create(
            source=source,
            sha256=digest,
            defaults={
                "ingestion_run": run,
                "external_id": external_id,
                "source_url": url,
                "collected_at": timezone.now(),
                "mime_type": "application/json",
                "byte_size": len(raw),
                "metadata": {
                    "record": payload,
                    "connector_version": CONNECTOR_VERSION,
                    "hash_algorithm": "SHA-256",
                    "hash_scope": "JSON canônico do registro retornado pela API; não representa bytes HTTP originais.",
                },
            },
        )
        archive_evidence_payload(evidence, raw)
        return created
