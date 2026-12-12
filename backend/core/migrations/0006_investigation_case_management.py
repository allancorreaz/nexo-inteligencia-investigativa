import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_alert_fingerprint"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="InvestigationCase",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("reference", models.CharField(blank=True, max_length=40, unique=True)),
                ("title", models.CharField(max_length=240)),
                ("objective", models.TextField()),
                ("hypothesis", models.TextField(blank=True)),
                ("scope", models.TextField(blank=True)),
                ("methodology", models.TextField(blank=True)),
                ("conclusion", models.TextField(blank=True)),
                ("limitations", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("draft", "Rascunho"), ("open", "Aberto"), ("under_review", "Em análise"), ("closed", "Encerrado"), ("archived", "Arquivado")], default="draft", max_length=20)),
                ("priority", models.CharField(choices=[("low", "Baixa"), ("normal", "Normal"), ("high", "Alta"), ("urgent", "Urgente")], default="normal", max_length=12)),
                ("classification", models.CharField(choices=[("internal", "Interno"), ("restricted", "Restrito")], default="internal", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="nexo_assigned_cases", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="nexo_created_cases", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-updated_at"], "indexes": [models.Index(fields=["status", "priority"], name="core_case_status_priority_idx"), models.Index(fields=["assigned_to", "status"], name="core_case_assigned_status_idx")]},
        ),
        migrations.CreateModel(
            name="CaseNote",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("body", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("author", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="nexo_case_notes", to=settings.AUTH_USER_MODEL)),
                ("case", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="notes", to="core.investigationcase")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="CaseEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("event_type", models.CharField(max_length=60)),
                ("details", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="nexo_case_events", to=settings.AUTH_USER_MODEL)),
                ("case", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="core.investigationcase")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddField(
            model_name="investigationcase",
            name="alerts",
            field=models.ManyToManyField(blank=True, related_name="investigation_cases", to="core.alert"),
        ),
        migrations.AddField(
            model_name="investigationcase",
            name="entities",
            field=models.ManyToManyField(blank=True, related_name="investigation_cases", to="core.entity"),
        ),
        migrations.AddField(
            model_name="investigationcase",
            name="evidence",
            field=models.ManyToManyField(blank=True, related_name="investigation_cases", to="core.evidence"),
        ),
        migrations.AddField(
            model_name="investigationcase",
            name="relationships",
            field=models.ManyToManyField(blank=True, related_name="investigation_cases", to="core.relationship"),
        ),
    ]
