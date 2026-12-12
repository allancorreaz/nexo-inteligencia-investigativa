import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_entity_relationship_foundation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AnalysisRule",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("key", models.SlugField(max_length=100, unique=True)),
                ("name", models.CharField(max_length=180)),
                ("version", models.CharField(default="1.0.0", max_length=30)),
                ("purpose", models.TextField()),
                ("method", models.TextField()),
                ("limitations", models.TextField()),
                ("default_severity", models.CharField(choices=[("info", "Informativo"), ("low", "Baixa"), ("medium", "Média"), ("high", "Alta")], default="info", max_length=12)),
                ("parameters", models.JSONField(blank=True, default=dict)),
                ("is_active", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["key", "-version"]},
        ),
        migrations.CreateModel(
            name="AnalysisRun",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("pending", "Pendente"), ("running", "Em execução"), ("succeeded", "Concluída"), ("failed", "Falhou")], default="pending", max_length=20)),
                ("parameters", models.JSONField(blank=True, default=dict)),
                ("records_examined", models.PositiveIntegerField(default=0)),
                ("alerts_created", models.PositiveIntegerField(default=0)),
                ("error_summary", models.TextField(blank=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("rule", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="runs", to="core.analysisrule")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="Alert",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=240)),
                ("summary", models.TextField()),
                ("rationale", models.TextField()),
                ("limitations", models.TextField()),
                ("severity", models.CharField(choices=[("info", "Informativo"), ("low", "Baixa"), ("medium", "Média"), ("high", "Alta")], max_length=12)),
                ("score", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("status", models.CharField(choices=[("new", "Novo"), ("under_review", "Em revisão"), ("follow_up", "Acompanhamento autorizado"), ("dismissed", "Descartado")], default="new", max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("analysis_run", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="alerts", to="core.analysisrun")),
                ("rule", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="alerts", to="core.analysisrule")),
            ],
            options={"ordering": ["-created_at"], "indexes": [models.Index(fields=["status", "severity"], name="core_alert_status_sev_idx"), models.Index(fields=["rule", "created_at"], name="core_alert_rule_date_idx")], "constraints": [models.CheckConstraint(condition=models.Q(("score__isnull", True), ("score__lte", 100), _connector="OR"), name="alert_score_at_most_100")]},
        ),
        migrations.CreateModel(
            name="AlertReviewEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("previous_status", models.CharField(choices=[("new", "Novo"), ("under_review", "Em revisão"), ("follow_up", "Acompanhamento autorizado"), ("dismissed", "Descartado")], max_length=20)),
                ("new_status", models.CharField(choices=[("new", "Novo"), ("under_review", "Em revisão"), ("follow_up", "Acompanhamento autorizado"), ("dismissed", "Descartado")], max_length=20)),
                ("note", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("alert", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="review_events", to="core.alert")),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="nexo_alert_reviews", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddField(
            model_name="alert",
            name="entities",
            field=models.ManyToManyField(blank=True, related_name="alerts", to="core.entity"),
        ),
        migrations.AddField(
            model_name="alert",
            name="relationships",
            field=models.ManyToManyField(blank=True, related_name="alerts", to="core.relationship"),
        ),
        migrations.AddField(
            model_name="alert",
            name="evidence",
            field=models.ManyToManyField(related_name="alerts", to="core.evidence"),
        ),
    ]
