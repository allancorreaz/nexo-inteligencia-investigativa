import uuid
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Source",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=180)),
                ("publisher", models.CharField(blank=True, max_length=180)),
                ("description", models.TextField(blank=True)),
                ("base_url", models.URLField(blank=True)),
                ("access_method", models.CharField(default="manual", max_length=40)),
                ("terms_reviewed", models.BooleanField(default=False)),
                ("status", models.CharField(choices=[("active", "Ativa"), ("preparation", "Em preparação"), ("paused", "Pausada"), ("disabled", "Desativada")], default="preparation", max_length=20)),
                ("expected_frequency", models.CharField(blank=True, max_length=80)),
                ("last_success_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="IngestionRun",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("pending", "Pendente"), ("running", "Em execução"), ("succeeded", "Concluída"), ("failed", "Falhou")], default="pending", max_length=20)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("records_seen", models.PositiveIntegerField(default=0)),
                ("records_created", models.PositiveIntegerField(default=0)),
                ("error_summary", models.TextField(blank=True)),
                ("connector_version", models.CharField(blank=True, max_length=40)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="runs", to="core.source")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Evidence",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("external_id", models.CharField(blank=True, max_length=240)),
                ("source_url", models.URLField(blank=True, max_length=1000)),
                ("collected_at", models.DateTimeField()),
                ("source_published_at", models.DateTimeField(blank=True, null=True)),
                ("sha256", models.CharField(max_length=64)),
                ("mime_type", models.CharField(blank=True, max_length=120)),
                ("byte_size", models.PositiveBigIntegerField(default=0)),
                ("storage_key", models.CharField(blank=True, max_length=500)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("ingestion_run", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="evidence", to="core.ingestionrun")),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="evidence", to="core.source")),
            ],
            options={"ordering": ["-collected_at"], "indexes": [models.Index(fields=["source", "-collected_at"], name="core_eviden_source__9a1e31_idx"), models.Index(fields=["sha256"], name="core_eviden_sha256_8d73b2_idx")], "constraints": [models.UniqueConstraint(fields=("source", "sha256"), name="unique_evidence_hash_per_source")]},
        ),
    ]
