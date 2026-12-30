import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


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


class Entity(models.Model):
    """Canonical entity; names are deliberately not unique to avoid unsafe merges."""

    class Type(models.TextChoices):
        PERSON = "person", "Pessoa"
        COMPANY = "company", "Empresa"
        PUBLIC_BODY = "public_body", "Órgão público"
        CONTRACT = "contract", "Contrato"
        OTHER = "other", "Outro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_type = models.CharField(max_length=20, choices=Type.choices)
    name = models.CharField(max_length=300)
    description = models.TextField(blank=True)
    municipality = models.ForeignKey(
        Municipality, on_delete=models.PROTECT, related_name="entities",
        null=True, blank=True,
    )
    state = models.ForeignKey(
        State, on_delete=models.PROTECT, related_name="entities",
        null=True, blank=True,
    )
    source_evidence = models.ManyToManyField(Evidence, related_name="entities", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "entity_type"]
        indexes = [
            models.Index(fields=["entity_type", "name"], name="core_entity_type_name_idx"),
        ]

    def __str__(self):
        return f"{self.name} ({self.get_entity_type_display()})"


class EntityIdentifier(models.Model):
    """An identifier asserted by a source; never merge entities from name alone."""

    class Type(models.TextChoices):
        CNPJ = "cnpj", "CNPJ"
        ELECTORAL = "electoral", "Identificador eleitoral"
        IBGE = "ibge", "Código IBGE"
        OFFICIAL = "official", "Identificador oficial"
        OTHER = "other", "Outro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="identifiers")
    identifier_type = models.CharField(max_length=20, choices=Type.choices)
    value = models.CharField(max_length=160)
    issuer = models.CharField(max_length=180, blank=True)
    source_evidence = models.ForeignKey(Evidence, on_delete=models.PROTECT, related_name="entity_identifiers")
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["identifier_type", "value"]
        indexes = [
            models.Index(fields=["identifier_type", "value"], name="core_ident_type_value_idx"),
            models.Index(fields=["entity", "identifier_type"], name="core_ident_entity_type_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_from__isnull=True) | models.Q(valid_to__gte=models.F("valid_from")),
                name="entity_identifier_valid_dates",
            ),
        ]

    def __str__(self):
        return f"{self.get_identifier_type_display()}: {self.value}"


class PublicRole(models.Model):
    """A time-bounded public role or public-status record backed by source evidence."""

    class Category(models.TextChoices):
        ELECTED_MANDATE = "elected_mandate", "Mandato eletivo"
        POLITICAL_APPOINTMENT = "political_appointment", "Cargo político"
        COMMISSIONED_POSITION = "commissioned_position", "Cargo comissionado"
        CAREER_POSITION = "career_position", "Cargo efetivo/de carreira"
        TEMPORARY_POSITION = "temporary_position", "Vínculo temporário"
        MILITARY_LINK = "military_link", "Vínculo militar"
        PUBLIC_FUNCTION = "public_function", "Função pública"
        OUTSOURCED_SERVICE = "outsourced_service", "Vínculo terceirizado publicado"
        CANDIDACY = "candidacy", "Candidatura"
        ELECTED_RESULT = "elected_result", "Resultado eleitoral: eleito"
        SUBSTITUTE_RESULT = "substitute_result", "Resultado eleitoral: suplente"
        PEP_CLASSIFICATION = "pep_classification", "Classificação PEP"
        CONTRACT_MANAGER = "contract_manager", "Gestor de contrato"
        CONTRACT_INSPECTOR = "contract_inspector", "Fiscal de contrato"
        BUDGET_AUTHORITY = "budget_authority", "Ordenador de despesa"
        BOARD_MEMBER = "board_member", "Membro de conselho"
        OTHER = "other", "Outro vínculo público"

    class Status(models.TextChoices):
        DOCUMENTED = "documented", "Documentado na fonte"
        REVIEWED = "reviewed", "Revisado"
        REJECTED = "rejected", "Rejeitado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    person = models.ForeignKey(
        Entity, on_delete=models.PROTECT, related_name="public_roles",
    )
    organization = models.ForeignKey(
        Entity, on_delete=models.PROTECT, related_name="organization_public_roles",
        null=True, blank=True,
    )
    role_name = models.CharField(max_length=240)
    category = models.CharField(max_length=32, choices=Category.choices)
    appointment_type = models.CharField(max_length=160, blank=True)
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.DOCUMENTED,
    )
    primary_evidence = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, related_name="primary_public_roles",
    )
    evidence = models.ManyToManyField(Evidence, related_name="public_roles")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-valid_from", "person__name", "role_name"]
        indexes = [
            models.Index(fields=["category", "status"], name="core_pubrole_cat_status_idx"),
            models.Index(fields=["person", "valid_from"], name="core_pubrole_person_start_idx"),
            models.Index(fields=["organization", "valid_from"], name="core_pubrole_org_start_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True)
                | models.Q(valid_from__isnull=True)
                | models.Q(valid_to__gte=models.F("valid_from")),
                name="public_role_valid_dates",
            ),
        ]

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if self.primary_evidence_id:
            self.evidence.add(self.primary_evidence_id)

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.person_id and self.person.entity_type != Entity.Type.PERSON:
            raise ValidationError({"person": "O titular do vínculo deve ser uma entidade do tipo pessoa."})
        if self.organization_id and self.organization.entity_type != Entity.Type.PUBLIC_BODY:
            raise ValidationError({"organization": "A organização deve ser uma entidade do tipo órgão público."})
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValidationError({"valid_to": "A data final não pode anteceder a data inicial."})

    def __str__(self):
        return f"{self.person.name} — {self.role_name}"


class EntityResolutionCandidate(models.Model):
    """A human-reviewable identity match proposal; never merges entities automatically."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente de revisão"
        SAME_ENTITY = "same_entity", "Confirmadas como a mesma entidade"
        DISTINCT_ENTITIES = "distinct_entities", "Confirmadas como entidades distintas"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entity_a = models.ForeignKey(
        Entity, on_delete=models.PROTECT, related_name="resolution_candidates_a",
    )
    entity_b = models.ForeignKey(
        Entity, on_delete=models.PROTECT, related_name="resolution_candidates_b",
    )
    identifier_type = models.CharField(max_length=20, choices=EntityIdentifier.Type.choices)
    identifier_value = models.CharField(max_length=160)
    issuer = models.CharField(max_length=180, blank=True)
    evidence_a = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, related_name="resolution_candidates_a",
    )
    evidence_b = models.ForeignKey(
        Evidence, on_delete=models.PROTECT, related_name="resolution_candidates_b",
    )
    confidence = models.PositiveSmallIntegerField(default=100)
    rationale = models.TextField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        related_name="nexo_entity_resolution_reviews", null=True, blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "-confidence", "-created_at"]
        indexes = [
            models.Index(fields=["status", "-confidence"], name="core_resolution_status_idx"),
            models.Index(fields=["identifier_type", "identifier_value"], name="core_resolution_identifier_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["entity_a", "entity_b", "identifier_type", "issuer", "identifier_value"],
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
        ]

    def save(self, *args, **kwargs):
        if self.entity_a_id and self.entity_b_id and str(self.entity_a_id) > str(self.entity_b_id):
            self.entity_a_id, self.entity_b_id = self.entity_b_id, self.entity_a_id
            self.evidence_a_id, self.evidence_b_id = self.evidence_b_id, self.evidence_a_id
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.entity_a.name} ↔ {self.entity_b.name} ({self.get_status_display()})"


class EntityResolutionReviewEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    candidate = models.ForeignKey(
        EntityResolutionCandidate, on_delete=models.PROTECT, related_name="review_events",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="nexo_entity_resolution_events",
    )
    previous_status = models.CharField(max_length=24, choices=EntityResolutionCandidate.Status.choices)
    new_status = models.CharField(max_length=24, choices=EntityResolutionCandidate.Status.choices)
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Relationship(models.Model):
    """A sourced, typed and optionally time-bounded relationship between entities."""

    class Status(models.TextChoices):
        OBSERVED = "observed", "Documentada na fonte"
        REVIEWED = "reviewed", "Revisada"
        REJECTED = "rejected", "Rejeitada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="outgoing_relationships")
    target_entity = models.ForeignKey(Entity, on_delete=models.PROTECT, related_name="incoming_relationships")
    relationship_type = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OBSERVED)
    evidence = models.ManyToManyField(Evidence, related_name="relationships")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["relationship_type", "status"], name="core_rel_type_status_idx"),
            models.Index(fields=["source_entity", "target_entity"], name="core_rel_entities_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(source_entity=models.F("target_entity")),
                name="relationship_entities_must_differ",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_from__isnull=True) | models.Q(valid_to__gte=models.F("valid_from")),
                name="relationship_valid_dates",
            ),
        ]

    def __str__(self):
        return f"{self.source_entity} — {self.relationship_type} — {self.target_entity}"


class AnalysisRule(models.Model):
    class Severity(models.TextChoices):
        INFO = "info", "Informativo"
        LOW = "low", "Baixa"
        MEDIUM = "medium", "Média"
        HIGH = "high", "Alta"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=180)
    version = models.CharField(max_length=30, default="1.0.0")
    purpose = models.TextField()
    method = models.TextField()
    limitations = models.TextField()
    default_severity = models.CharField(max_length=12, choices=Severity.choices, default=Severity.INFO)
    parameters = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key", "-version"]

    def __str__(self):
        return f"{self.key} v{self.version}"


class AnalysisRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        RUNNING = "running", "Em execução"
        SUCCEEDED = "succeeded", "Concluída"
        FAILED = "failed", "Falhou"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule = models.ForeignKey(AnalysisRule, on_delete=models.PROTECT, related_name="runs")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    parameters = models.JSONField(default=dict, blank=True)
    records_examined = models.PositiveIntegerField(default=0)
    alerts_created = models.PositiveIntegerField(default=0)
    error_summary = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.rule.key} — {self.get_status_display()}"


class Alert(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Novo"
        UNDER_REVIEW = "under_review", "Em revisão"
        FOLLOW_UP = "follow_up", "Acompanhamento autorizado"
        DISMISSED = "dismissed", "Descartado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule = models.ForeignKey(AnalysisRule, on_delete=models.PROTECT, related_name="alerts")
    analysis_run = models.ForeignKey(AnalysisRun, on_delete=models.PROTECT, related_name="alerts")
    title = models.CharField(max_length=240)
    summary = models.TextField()
    rationale = models.TextField()
    limitations = models.TextField()
    severity = models.CharField(max_length=12, choices=AnalysisRule.Severity.choices)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    fingerprint = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    entities = models.ManyToManyField(Entity, related_name="alerts", blank=True)
    relationships = models.ManyToManyField(Relationship, related_name="alerts", blank=True)
    evidence = models.ManyToManyField(Evidence, related_name="alerts")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "severity"], name="core_alert_status_sev_idx"),
            models.Index(fields=["rule", "created_at"], name="core_alert_rule_date_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(score__isnull=True) | models.Q(score__lte=100),
                name="alert_score_at_most_100",
            ),
            models.UniqueConstraint(
                fields=["rule", "fingerprint"],
                condition=~models.Q(fingerprint=""),
                name="unique_alert_rule_fingerprint",
            ),
        ]

    def __str__(self):
        return self.title


class AlertReviewEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    alert = models.ForeignKey(Alert, on_delete=models.PROTECT, related_name="review_events")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="nexo_alert_reviews")
    previous_status = models.CharField(max_length=20, choices=Alert.Status.choices)
    new_status = models.CharField(max_length=20, choices=Alert.Status.choices)
    note = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.alert.title}: {self.previous_status} → {self.new_status}"


class InvestigationCase(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Rascunho"
        OPEN = "open", "Aberto"
        UNDER_REVIEW = "under_review", "Em análise"
        CLOSED = "closed", "Encerrado"
        ARCHIVED = "archived", "Arquivado"

    class Priority(models.TextChoices):
        LOW = "low", "Baixa"
        NORMAL = "normal", "Normal"
        HIGH = "high", "Alta"
        URGENT = "urgent", "Urgente"

    class Classification(models.TextChoices):
        INTERNAL = "internal", "Interno"
        RESTRICTED = "restricted", "Restrito"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference = models.CharField(max_length=40, unique=True, blank=True)
    title = models.CharField(max_length=240)
    objective = models.TextField()
    hypothesis = models.TextField(blank=True)
    scope = models.TextField(blank=True)
    methodology = models.TextField(blank=True)
    conclusion = models.TextField(blank=True)
    limitations = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    priority = models.CharField(max_length=12, choices=Priority.choices, default=Priority.NORMAL)
    classification = models.CharField(max_length=12, choices=Classification.choices, default=Classification.INTERNAL)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="nexo_created_cases",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="nexo_assigned_cases",
        null=True, blank=True,
    )
    entities = models.ManyToManyField(Entity, related_name="investigation_cases", blank=True)
    relationships = models.ManyToManyField(Relationship, related_name="investigation_cases", blank=True)
    alerts = models.ManyToManyField(Alert, related_name="investigation_cases", blank=True)
    evidence = models.ManyToManyField(Evidence, related_name="investigation_cases", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["status", "priority"], name="core_case_status_priority_idx"),
            models.Index(fields=["assigned_to", "status"], name="core_case_assigned_status_idx"),
        ]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = f"NEXO-{timezone.now().year}-{uuid.uuid4().hex[:8].upper()}"
        if self.status == self.Status.CLOSED and self.closed_at is None:
            self.closed_at = timezone.now()
        if self.status != self.Status.CLOSED:
            self.closed_at = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.reference} — {self.title}"


class CaseNote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.PROTECT, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="nexo_case_notes")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Nota de {self.case.reference} em {self.created_at:%Y-%m-%d}"


class CaseEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case = models.ForeignKey(InvestigationCase, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="nexo_case_events")
    event_type = models.CharField(max_length=60)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.case.reference}: {self.event_type}"


class CollectionCursor(models.Model):
    """Cursor incremental por fonte: coletar só o novo, nunca revarrer tudo."""
    source = models.OneToOneField(Source, on_delete=models.CASCADE, related_name="cursor")
    cursor = models.CharField(max_length=240, blank=True)
    last_collected_at = models.DateTimeField(null=True, blank=True)
    records_total = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class PublicWork(models.Model):
    """Obra/contrato de obra normalizado (PNCP/TCE/Transferegov/ObrasGov).

    Só campos normalizados; payload bruto fica fora do banco (hash+URL).
    Sinal não é prova de crime: ver WorkSignal e docs/OBRAS.md.
    """
    class Status(models.TextChoices):
        UNKNOWN = "unknown", "Desconhecido"
        IN_PROGRESS = "in_progress", "Em execução"
        STOPPED = "stopped", "Paralisada"
        FINISHED = "finished", "Concluída"
        CANCELLED = "cancelled", "Cancelada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="public_works")
    external_id = models.CharField(max_length=240)
    title = models.CharField(max_length=400)
    agency_name = models.CharField(max_length=300, blank=True)
    agency_cnpj = models.CharField(max_length=14, blank=True, db_index=True)
    company_name = models.CharField(max_length=300, blank=True)
    company_cnpj = models.CharField(max_length=14, blank=True, db_index=True)
    municipality_name = models.CharField(max_length=160, blank=True)
    state_abbreviation = models.CharField(max_length=2, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNKNOWN, db_index=True)
    procurement_type = models.CharField(max_length=120, blank=True)
    contracted_value = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    paid_value = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    amendments_value = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    amendments_count = models.PositiveIntegerField(default=0)
    started_at = models.DateField(null=True, blank=True)
    planned_end_at = models.DateField(null=True, blank=True)
    actual_end_at = models.DateField(null=True, blank=True)
    last_movement_at = models.DateField(null=True, blank=True)
    physical_progress_percent = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    evidence = models.ManyToManyField(Evidence, related_name="public_works", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["source", "external_id"], name="unique_work_per_source")]
        indexes = [models.Index(fields=["status", "state_abbreviation"], name="core_work_status_uf_idx"),
                   models.Index(fields=["company_cnpj", "status"], name="core_work_company_idx")]


class WorkSignal(models.Model):
    """Sinal explicável de obra para revisão humana. Nunca afirma crime."""
    class Status(models.TextChoices):
        NEW = "new", "Novo"
        UNDER_REVIEW = "under_review", "Em revisão"
        DOSSIER_READY = "dossier_ready", "Dossiê pronto"
        DISMISSED = "dismissed", "Descartado"
        REPORTED = "reported", "Denunciado ao órgão"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work = models.ForeignKey(PublicWork, on_delete=models.CASCADE, related_name="signals")
    rule_key = models.SlugField(max_length=80, db_index=True)
    title = models.CharField(max_length=240)
    explanation = models.TextField()
    score = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    fingerprint = models.CharField(max_length=64)
    evidence = models.ManyToManyField(Evidence, related_name="work_signals", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["work", "fingerprint"], name="unique_work_signal"),
                       models.CheckConstraint(condition=models.Q(score__lte=100), name="work_signal_score_max")]


class LegalAcceptance(models.Model):
    """Registro de que o usuário declarou ter lido Termos/Política (versão e data)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="nexo_legal_acceptances")
    version = models.CharField(max_length=60)
    accepted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-accepted_at"]
