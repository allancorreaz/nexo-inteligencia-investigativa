"""Coleta contratos de obra do PNCP (fonte oficial), normalizados.

Incremental por janela de datas + cursor, limite por fonte e freio de cota.
Payload bruto não entra no banco: só hash SHA-256, URL e campos normalizados.
"""
import hashlib, json, re, urllib.parse, urllib.request
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from core.evidence_storage import archive_evidence_payload, canonical_json_bytes
from core.models import CollectionCursor, Evidence, IngestionRun, PublicWork, Source
from core.quota import assert_budget, source_limit

SOURCE_NAME = "PNCP — Obras e contratos de engenharia"
API = "https://pncp.gov.br/api/consulta/v1/contratos"
KEYWORDS = ("obra", "constru", "pavimenta", "reforma", "engenharia", "ponte", "escola", "hospital", "saneamento", "drenagem", "asfalto")

def dec(value):
    try: return Decimal(str(value)) if value not in (None, "") else None
    except InvalidOperation: return None

def parse_date(value):
    if not value: return None
    try: return date.fromisoformat(str(value)[:10])
    except ValueError: return None

class Command(BaseCommand):
    help = "Coleta obras do PNCP de forma incremental e econômica."
    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=7)
        parser.add_argument("--max-paginas", type=int, default=5)
        parser.add_argument("--tamanho-pagina", type=int, default=100)
        parser.add_argument("--limite", type=int, default=None)
        parser.add_argument("--ignorar-cota", action="store_true")
    def handle(self, *args, **options):
        assert_budget(allow_over=options["ignorar_cota"])
        limit = source_limit(options["limite"])
        source, _ = Source.objects.get_or_create(name=SOURCE_NAME, defaults={
            "publisher": "Governo Federal", "base_url": "https://pncp.gov.br",
            "access_method": "api", "expected_frequency": "Semanal (pesada)",
            "description": "Contratos de obra/engenharia do PNCP normalizados para sinais de revisão."})
        cursor, _ = CollectionCursor.objects.get_or_create(source=source)
        end = date.today()
        start = parse_date(cursor.cursor) or (end - timedelta(days=options["dias"]))
        run = IngestionRun.objects.create(source=source, status=IngestionRun.Status.RUNNING,
                                          started_at=timezone.now(), connector_version="obras-1.0")
        seen = created = works = 0
        try:
            for page in range(1, options["max_paginas"] + 1):
                if seen >= limit: break
                params = urllib.parse.urlencode({"dataInicial": start.strftime("%Y%m%d"),
                    "dataFinal": end.strftime("%Y%m%d"), "pagina": page,
                    "tamanhoPagina": options["tamanho_pagina"]})
                req = urllib.request.Request(f"{API}?{params}", headers={"Accept": "application/json",
                    "User-Agent": "NEXO-Inteligencia-Investigativa/obras-1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    records = json.loads(resp.read().decode("utf-8-sig")).get("data") or []
                if not records: break
                for record in records:
                    if seen >= limit: break
                    seen += 1
                    title = str(record.get("objetoContrato") or "")
                    if not any(k in title.lower() for k in KEYWORDS): continue
                    works += 1
                    content = canonical_json_bytes(record)
                    digest = hashlib.sha256(content).hexdigest()
                    external_id = str(record.get("numeroControlePNCP") or digest)
                    evidence, ev_created = Evidence.objects.get_or_create(source=source, sha256=digest, defaults={
                        "ingestion_run": run, "external_id": external_id, "source_url": API,
                        "collected_at": timezone.now(), "mime_type": "application/json",
                        "byte_size": len(content), "metadata": {"connector_version": "obras-1.0"}})
                    if ev_created:
                        archive_evidence_payload(evidence, content); created += 1
                    org = record.get("orgaoEntidade") or {}; unit = record.get("unidadeOrgao") or {}
                    work, _ = PublicWork.objects.update_or_create(source=source, external_id=external_id, defaults={
                        "title": title[:400], "agency_name": str(org.get("razaoSocial") or "")[:300],
                        "agency_cnpj": re.sub(r"\D", "", str(org.get("cnpj") or ""))[:14],
                        "company_name": str(record.get("nomeRazaoSocialFornecedor") or "")[:300],
                        "company_cnpj": re.sub(r"\D", "", str(record.get("niFornecedor") or ""))[:14],
                        "municipality_name": str(unit.get("municipioNome") or "")[:160],
                        "state_abbreviation": str(unit.get("ufSigla") or "")[:2].upper(),
                        "procurement_type": str((record.get("tipoContrato") or {}).get("nome") or "")[:120],
                        "contracted_value": dec(record.get("valorGlobal") or record.get("valorInicial")),
                        "paid_value": dec(record.get("valorAcumulado")),
                        "started_at": parse_date(record.get("dataVigenciaInicio")),
                        "planned_end_at": parse_date(record.get("dataVigenciaFim")),
                        "last_movement_at": parse_date(record.get("dataAtualizacao") or record.get("dataPublicacaoPncp")),
                        "source_url": f"https://pncp.gov.br/app/contratos/{external_id}"})
                    work.evidence.add(evidence)
            cursor.cursor = end.isoformat(); cursor.last_collected_at = timezone.now()
            cursor.records_total += seen; cursor.save()
            run.records_seen, run.records_created = seen, created
            run.status, run.finished_at = IngestionRun.Status.SUCCEEDED, timezone.now(); run.save()
            self.stdout.write(self.style.SUCCESS(f"Obras PNCP: {seen} vistos, {works} obras, {created} evidências novas, cursor={cursor.cursor}."))
        except Exception as exc:
            run.status, run.error_summary, run.finished_at = IngestionRun.Status.FAILED, str(exc)[:4000], timezone.now(); run.save()
            raise CommandError(f"Falha coleta obras PNCP: {exc}") from exc
