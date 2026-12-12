import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0006_investigation_case_management"),
    ]

    operations = [
        migrations.CreateModel(
            name="PublicRole",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("role_name", models.CharField(max_length=240)),
                ("category", models.CharField(choices=[
                    ("elected_mandate", "Mandato eletivo"),
                    ("political_appointment", "Cargo político"),
                    ("commissioned_position", "Cargo comissionado"),
                    ("career_position", "Cargo efetivo/de carreira"),
                    ("temporary_position", "Vínculo temporário"),
                    ("military_link", "Vínculo militar"),
                    ("public_function", "Função pública"),
                    ("outsourced_service", "Vínculo terceirizado publicado"),
                    ("candidacy", "Candidatura"),
                    ("elected_result", "Resultado eleitoral: eleito"),
                    ("substitute_result", "Resultado eleitoral: suplente"),
                    ("pep_classification", "Classificação PEP"),
                    ("contract_manager", "Gestor de contrato"),
                    ("contract_inspector", "Fiscal de contrato"),
                    ("budget_authority", "Ordenador de despesa"),
                    ("board_member", "Membro de conselho"),
                    ("other", "Outro vínculo público"),
                ], max_length=32)),
                ("appointment_type", models.CharField(blank=True, max_length=160)),
                ("valid_from", models.DateField(blank=True, null=True)),
                ("valid_to", models.DateField(blank=True, null=True)),
                ("status", models.CharField(
                    choices=[
                        ("documented", "Documentado na fonte"),
                        ("reviewed", "Revisado"),
                        ("rejected", "Rejeitado"),
                    ],
                    default="documented",
                    max_length=20,
                )),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("primary_evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="primary_public_roles", to="core.evidence")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("evidence", models.ManyToManyField(related_name="public_roles", to="core.evidence")),
                ("organization", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                    related_name="organization_public_roles", to="core.entity",
                )),
                ("person", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="public_roles", to="core.entity",
                )),
            ],
            options={
                "ordering": ["-valid_from", "person__name", "role_name"],
                "indexes": [
                    models.Index(fields=["category", "status"], name="core_pubrole_cat_status_idx"),
                    models.Index(fields=["person", "valid_from"], name="core_pubrole_person_start_idx"),
                    models.Index(fields=["organization", "valid_from"], name="core_pubrole_org_start_idx"),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(valid_to__isnull=True)
                        | models.Q(valid_from__isnull=True)
                        | models.Q(valid_to__gte=models.F("valid_from")),
                        name="public_role_valid_dates",
                    ),
                ],
            },
        ),
    ]
