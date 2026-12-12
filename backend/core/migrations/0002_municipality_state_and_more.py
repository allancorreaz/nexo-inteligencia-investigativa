import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="State",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ibge_id", models.PositiveIntegerField(unique=True)),
                ("name", models.CharField(max_length=120)),
                ("abbreviation", models.CharField(max_length=2, unique=True)),
                ("region", models.CharField(blank=True, max_length=40)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Estado", "verbose_name_plural": "Estados", "ordering": ["abbreviation"]},
        ),
        migrations.CreateModel(
            name="Municipality",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ibge_id", models.PositiveIntegerField(unique=True)),
                ("name", models.CharField(max_length=160)),
                ("intermediate_region", models.CharField(blank=True, max_length=160)),
                ("immediate_region", models.CharField(blank=True, max_length=160)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "Município", "verbose_name_plural": "Municípios", "ordering": ["state__abbreviation", "name"]},
        ),
        migrations.RenameIndex(
            model_name="evidence",
            new_name="core_eviden_source__c5f9fa_idx",
            old_name="core_eviden_source__9a1e31_idx",
        ),
        migrations.RenameIndex(
            model_name="evidence",
            new_name="core_eviden_sha256_73fe6a_idx",
            old_name="core_eviden_sha256_8d73b2_idx",
        ),
        migrations.AddField(
            model_name="municipality",
            name="state",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="municipalities", to="core.state"),
        ),
        migrations.AddIndex(
            model_name="municipality",
            index=models.Index(fields=["state", "name"], name="core_mun_state_name_idx"),
        ),
    ]
