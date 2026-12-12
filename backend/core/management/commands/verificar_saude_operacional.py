import json
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count
from django.utils import timezone

from core.models import (
    Alert,
    AnalysisRun,
    EntityResolutionCandidate,
    Evidence,
    IngestionRun,
    PublicRole,
    Relationship,
    Source,
)


class Command(BaseCommand):
    help = "Gera relatório de saúde operacional, ingestão e integridade de evidências do NEXO."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", dest="as_json")
        parser.add_argument("--strict", action="store_true", help="Retorna erro se houver falhas ou lacunas críticas.")

    def handle(self, *args, **options):
        now = timezone.now()
        day_ago = now - timedelta(hours=24)
        two_hours_ago = now - timedelta(hours=2)

        sources = {
            "total": Source.objects.count(),
            "active": Source.objects.filter(status=Source.Status.ACTIVE).count(),
            "preparation": Source.objects.filter(status=Source.Status.PREPARATION).count(),
            "paused": Source.objects.filter(status=Source.Status.PAUSED).count(),
            "disabled": Source.objects.filter(status=Source.Status.DISABLED).count(),
            "active_never_collected": Source.objects.filter(
                status=Source.Status.ACTIVE,
                last_success_at__isnull=True,
            ).count(),
        }
        ingestion = {
            "total": IngestionRun.objects.count(),
            "running": IngestionRun.objects.filter(status=IngestionRun.Status.RUNNING).count(),
            "running_overdue_2h": IngestionRun.objects.filter(
                status=IngestionRun.Status.RUNNING,
                started_at__lt=two_hours_ago,
            ).count(),
            "failed_24h": IngestionRun.objects.filter(
                status=IngestionRun.Status.FAILED,
                created_at__gte=day_ago,
            ).count(),
            "succeeded_24h": IngestionRun.objects.filter(
                status=IngestionRun.Status.SUCCEEDED,
                finished_at__gte=day_ago,
            ).count(),
        }
        analysis = {
            "total": AnalysisRun.objects.count(),
            "running": AnalysisRun.objects.filter(status=AnalysisRun.Status.RUNNING).count(),
            "failed_24h": AnalysisRun.objects.filter(
                status=AnalysisRun.Status.FAILED,
                created_at__gte=day_ago,
            ).count(),
            "succeeded_24h": AnalysisRun.objects.filter(
                status=AnalysisRun.Status.SUCCEEDED,
                finished_at__gte=day_ago,
            ).count(),
        }
        evidence = {
            "total": Evidence.objects.count(),
            "missing_archive_key": Evidence.objects.filter(storage_key="").count(),
            "missing_source_url": Evidence.objects.filter(source_url="").count(),
        }
        relationships = {
            "total": Relationship.objects.count(),
            "without_evidence": Relationship.objects.annotate(
                evidence_count=Count("evidence"),
            ).filter(evidence_count=0).count(),
            "rejected": Relationship.objects.filter(status=Relationship.Status.REJECTED).count(),
        }
        alerts = {
            "total": Alert.objects.count(),
            "pending_review": Alert.objects.filter(status__in=[Alert.Status.NEW, Alert.Status.UNDER_REVIEW]).count(),
            "without_evidence": Alert.objects.annotate(
                evidence_count=Count("evidence"),
            ).filter(evidence_count=0).count(),
        }
        identity_resolution = {
            "pending_review": EntityResolutionCandidate.objects.filter(
                status=EntityResolutionCandidate.Status.PENDING,
            ).count(),
            "reviewed": EntityResolutionCandidate.objects.exclude(
                status=EntityResolutionCandidate.Status.PENDING,
            ).count(),
        }
        public_roles = {
            "total": PublicRole.objects.count(),
            "without_additional_evidence": PublicRole.objects.annotate(
                evidence_count=Count("evidence"),
            ).filter(evidence_count=0).count(),
        }

        latest_runs = [
            {
                "source": run.source.name,
                "status": run.status,
                "started_at": run.started_at.isoformat() if run.started_at else None,
                "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                "records_seen": run.records_seen,
                "records_created": run.records_created,
                "error_summary": run.error_summary,
            }
            for run in IngestionRun.objects.select_related("source").order_by("-created_at")[:10]
        ]
        source_status = [
            {
                "name": source.name,
                "status": source.status,
                "last_success_at": source.last_success_at.isoformat() if source.last_success_at else None,
                "expected_frequency": source.expected_frequency,
            }
            for source in Source.objects.order_by("name")
        ]

        report = {
            "generated_at": now.isoformat(),
            "sources": sources,
            "ingestion": ingestion,
            "analysis": analysis,
            "evidence": evidence,
            "relationships": relationships,
            "alerts": alerts,
            "identity_resolution": identity_resolution,
            "public_roles": public_roles,
            "latest_ingestion_runs": latest_runs,
            "source_status": source_status,
        }
        if options["as_json"]:
            self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            self.stdout.write(self.style.SUCCESS("NEXO — Saúde operacional"))
            for section, values in report.items():
                if isinstance(values, dict):
                    self.stdout.write(f"\n{section}:")
                    for key, value in values.items():
                        self.stdout.write(f"  {key}: {value}")
            self.stdout.write(f"\nÚltimas execuções de coleta: {len(latest_runs)}")
            for run in latest_runs:
                self.stdout.write(
                    f"  {run['source']} — {run['status']} — "
                    f"vistos: {run['records_seen']} — novos: {run['records_created']}"
                )

        critical = (
            sources["active_never_collected"]
            + ingestion["running_overdue_2h"]
            + ingestion["failed_24h"]
            + analysis["failed_24h"]
            + evidence["missing_archive_key"]
            + relationships["without_evidence"]
            + alerts["without_evidence"]
        )
        if options["strict"] and critical:
            raise CommandError(
                f"Saúde operacional não passou no modo estrito: {critical} ocorrências críticas."
            )
