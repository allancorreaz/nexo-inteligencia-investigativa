from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.evidence_storage import strip_raw_payload
from core.models import Evidence

class Command(BaseCommand):
    help = "Remove payload bruto de Evidence.metadata (mantém hash/URL/metadados). Dry-run por padrão."
    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--dias", type=int, default=None, help="Só evidências coletadas há mais de N dias")
        parser.add_argument("--limite", type=int, default=10000)
    def handle(self, *args, **options):
        dias = options["dias"] if options["dias"] is not None else settings.NEXO_EVIDENCE_RAW_RETENTION_DAYS
        qs = Evidence.objects.filter(collected_at__lt=timezone.now() - timedelta(days=dias)).order_by("collected_at")[:options["limite"]]
        total = removed_bytes = changed = 0
        for evidence in qs.iterator():
            total += 1
            metadata, removed = strip_raw_payload(evidence.metadata)
            if removed:
                changed += 1; removed_bytes += removed
                if options["apply"]:
                    metadata.setdefault("_archive", {"backend": "source-reproducible", "sha256": evidence.sha256})
                    evidence.metadata = metadata
                    if evidence.storage_key.startswith("postgres-jsonb:"):
                        evidence.storage_key = f"source:{evidence.sha256}"
                    evidence.save(update_fields=["metadata", "storage_key"])
        mode = "aplicado" if options["apply"] else "dry-run"
        self.stdout.write(f"{mode}: {changed}/{total} evidências com payload bruto, {removed_bytes/1048576:.2f}MB removíveis (retenção {dias}d).")
