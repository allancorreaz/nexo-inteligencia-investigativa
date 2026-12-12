import uuid

from django.db import models


class Source(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Ativa"
        PREPARATION = "preparation", "Em preparação"
        PAUSED = "paused", "Pausada"
        DISABLED = "disabled", "Desativada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=180)
    publisher = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    base_url = models.URLField(blank=True)
    access_method = models.CharField(max_length=40, default="manual")
    terms_reviewed = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PREPARATION)
    expected_frequency = models.CharField(max_length=80, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class IngestionRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        RUNNING = "running", "Em execução"
        SUCCEEDED = "succeeded", "Concluída"
        FAILED = "failed", "Falhou"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="runs")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    records_seen = models.PositiveIntegerField(default=0)
    records_created = models.PositiveIntegerField(default=0)
    error_summary = models.TextField(blank=True)
    connector_version = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Evidence(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="evidence")
    ingestion_run = models.ForeignKey(IngestionRun, on_delete=models.PROTECT, related_name="evidence", null=True, blank=True)
    external_id = models.CharField(max_length=240, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    collected_at = models.DateTimeField()
    source_published_at = models.DateTimeField(null=True, blank=True)
    sha256 = models.CharField(max_length=64)
    mime_type = models.CharField(max_length=120, blank=True)
    byte_size = models.PositiveBigIntegerField(default=0)
    storage_key = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-collected_at"]
        constraints = [
            models.UniqueConstraint(fields=["source", "sha256"], name="unique_evidence_hash_per_source")
        ]
        indexes = [
            models.Index(fields=["source", "-collected_at"]),
            models.Index(fields=["sha256"]),
        ]


class State(models.Model):
    ibge_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=120)
    abbreviation = models.CharField(max_length=2, unique=True)
    region = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["abbreviation"]
        verbose_name = "Estado"
        verbose_name_plural = "Estados"

    def __str__(self):
        return f"{self.abbreviation} — {self.name}"


class Municipality(models.Model):
    ibge_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=160)
    state = models.ForeignKey(State, on_delete=models.PROTECT, related_name="municipalities")
    intermediate_region = models.CharField(max_length=160, blank=True)
    immediate_region = models.CharField(max_length=160, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state__abbreviation", "name"]
        verbose_name = "Município"
        verbose_name_plural = "Municípios"
        indexes = [models.Index(fields=["state", "name"], name="core_mun_state_name_idx")]

    def __str__(self):
        return f"{self.name}/{self.state.abbreviation}"
