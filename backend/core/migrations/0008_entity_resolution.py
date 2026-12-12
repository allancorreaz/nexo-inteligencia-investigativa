import uuid

from django.conf import settings
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0007_publicrole"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EntityResolutionCandidate",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("identifier_type", models.CharField(choices=[
                    ("cnpj", "CNPJ"),
                    ("electoral", "Identificador eleitoral"),
                    ("ibge", "Código IBGE"),
                    ("official", "Identificador oficial"),
                    ("other", "Outro"),
                ], max_length=20)),
                ("identifier_value", models.CharField(max_length=160)),
                ("issuer", models.CharField(blank=True, max_length=180)),
                ("confidence", models.PositiveSmallIntegerField(default=100)),
                ("rationale", models.TextField()),
                ("status", models.CharField(choices=[
                    ("pending", "Pendente de revisão"),
                    ("same_entity", "Confirmadas como a mesma entidade"),
                    ("distinct_entities", "Confirmadas como entidades distintas"),
                ], default="pending", max_length=24)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("review_note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("entity_a", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="resolution_candidates_a", to="core.entity",
                )),
                ("entity_b", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="resolution_candidates_b", to="core.entity",
                )),
                ("evidence_a", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="resolution_candidates_a", to="core.evidence",
                )),
                ("evidence_b", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="resolution_candidates_b", to="core.evidence",
                )),
                ("reviewed_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="nexo_entity_resolution_reviews", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "ordering": ["status", "-confidence", "-created_at"],
                "indexes": [
                    models.Index(fields=["status", "-confidence"], name="core_resolution_status_idx"),
                    models.Index(fields=["identifier_type", "identifier_value"], name="core_resolution_identifier_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("entity_a", "entity_b", "identifier_type", "issuer", "identifier_value"),
                        name="unique_entity_resolution_match",
                    ),
                    models.CheckConstraint(
                        condition=~models.Q(entity_a=models.F("entity_b")),
                        name="resolution_entities_must_differ",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(confidence__lte=100),
                        name="resolution_confidence_at_most_100",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="EntityResolutionReviewEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("previous_status", models.CharField(choices=[
                    ("pending", "Pendente de revisão"),
                    ("same_entity", "Confirmadas como a mesma entidade"),
                    ("distinct_entities", "Confirmadas como entidades distintas"),
                ], max_length=24)),
                ("new_status", models.CharField(choices=[
                    ("pending", "Pendente de revisão"),
                    ("same_entity", "Confirmadas como a mesma entidade"),
                    ("distinct_entities", "Confirmadas como entidades distintas"),
                ], max_length=24)),
                ("note", models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("candidate", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="review_events", to="core.entityresolutioncandidate",
                )),
                ("reviewer", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="nexo_entity_resolution_events", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
