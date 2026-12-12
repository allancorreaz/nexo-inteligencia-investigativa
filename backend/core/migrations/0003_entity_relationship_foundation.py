import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0002_municipality_state_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="Entity",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("entity_type", models.CharField(choices=[("person", "Pessoa"), ("company", "Empresa"), ("public_body", "Órgão público"), ("contract", "Contrato"), ("other", "Outro")], max_length=20)),
                ("name", models.CharField(max_length=300)),
                ("description", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("municipality", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="entities", to="core.municipality")),
                ("state", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="entities", to="core.state")),
            ],
            options={"ordering": ["name", "entity_type"], "indexes": [models.Index(fields=["entity_type", "name"], name="core_entity_type_name_idx")]},
        ),
        migrations.CreateModel(
            name="EntityIdentifier",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("identifier_type", models.CharField(choices=[("cnpj", "CNPJ"), ("electoral", "Identificador eleitoral"), ("ibge", "Código IBGE"), ("official", "Identificador oficial"), ("other", "Outro")], max_length=20)),
                ("value", models.CharField(max_length=160)),
                ("issuer", models.CharField(blank=True, max_length=180)),
                ("valid_from", models.DateField(blank=True, null=True)),
                ("valid_to", models.DateField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("entity", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="identifiers", to="core.entity")),
                ("source_evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="entity_identifiers", to="core.evidence")),
            ],
            options={"ordering": ["identifier_type", "value"], "indexes": [models.Index(fields=["identifier_type", "value"], name="core_ident_type_value_idx"), models.Index(fields=["entity", "identifier_type"], name="core_ident_entity_type_idx")], "constraints": [models.CheckConstraint(condition=models.Q(("valid_to__isnull", True), ("valid_from__isnull", True), ("valid_to__gte", models.F("valid_from")), _connector="OR"), name="entity_identifier_valid_dates")]},
        ),
        migrations.CreateModel(
            name="Relationship",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("relationship_type", models.CharField(max_length=80)),
                ("description", models.TextField(blank=True)),
                ("valid_from", models.DateField(blank=True, null=True)),
                ("valid_to", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("observed", "Documentada na fonte"), ("reviewed", "Revisada"), ("rejected", "Rejeitada")], default="observed", max_length=20)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("source_entity", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="outgoing_relationships", to="core.entity")),
                ("target_entity", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="incoming_relationships", to="core.entity")),
            ],
            options={"ordering": ["-created_at"], "indexes": [models.Index(fields=["relationship_type", "status"], name="core_rel_type_status_idx"), models.Index(fields=["source_entity", "target_entity"], name="core_rel_entities_idx")], "constraints": [models.CheckConstraint(condition=models.Q(("source_entity", models.F("target_entity")), _negated=True), name="relationship_entities_must_differ"), models.CheckConstraint(condition=models.Q(("valid_to__isnull", True), ("valid_from__isnull", True), ("valid_to__gte", models.F("valid_from")), _connector="OR"), name="relationship_valid_dates")]},
        ),
        migrations.AddField(
            model_name="entity",
            name="source_evidence",
            field=models.ManyToManyField(blank=True, related_name="entities", to="core.evidence"),
        ),
        migrations.AddField(
            model_name="relationship",
            name="evidence",
            field=models.ManyToManyField(related_name="relationships", to="core.evidence"),
        ),
    ]
