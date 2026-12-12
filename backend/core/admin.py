from django.contrib import admin

from .models import (
    Alert, AlertReviewEvent, AnalysisRule, AnalysisRun, CaseEvent, CaseNote, Entity,
    EntityIdentifier, Evidence, IngestionRun, Municipality,
    EntityResolutionCandidate, EntityResolutionReviewEvent, InvestigationCase, PublicRole, Relationship, Source, State,
)


@admin.register(Source)
class SourceAdmin(admin.ModelAdmin):
    list_display = ("name", "publisher", "status", "terms_reviewed", "last_success_at")
    list_filter = ("status", "terms_reviewed")
    search_fields = ("name", "publisher")


@admin.register(IngestionRun)
class IngestionRunAdmin(admin.ModelAdmin):
    list_display = ("source", "status", "records_seen", "records_created", "created_at")
    list_filter = ("status", "source")
    readonly_fields = ("id", "created_at")


@admin.register(Evidence)
class EvidenceAdmin(admin.ModelAdmin):
    list_display = ("source", "external_id", "sha256", "collected_at")
    search_fields = ("external_id", "sha256")
    readonly_fields = ("id", "created_at", "sha256")


@admin.register(State)
class StateAdmin(admin.ModelAdmin):
    list_display = ("abbreviation", "name", "region", "ibge_id")
    search_fields = ("name", "abbreviation")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Municipality)
class MunicipalityAdmin(admin.ModelAdmin):
    list_display = ("name", "state", "ibge_id")
    list_filter = ("state__abbreviation",)
    search_fields = ("name", "state__name", "state__abbreviation")
    readonly_fields = ("created_at", "updated_at")



class EntityIdentifierInline(admin.TabularInline):
    model = EntityIdentifier
    extra = 0
    readonly_fields = ("id", "created_at")


@admin.register(Entity)
class EntityAdmin(admin.ModelAdmin):
    list_display = ("name", "entity_type", "state", "municipality", "is_active")
    list_filter = ("entity_type", "is_active", "state")
    search_fields = ("name", "description")
    filter_horizontal = ("source_evidence",)
    inlines = (EntityIdentifierInline,)
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(EntityIdentifier)
class EntityIdentifierAdmin(admin.ModelAdmin):
    list_display = ("identifier_type", "value", "entity", "issuer", "source_evidence")
    list_filter = ("identifier_type", "issuer")
    search_fields = ("value", "entity__name", "issuer")
    readonly_fields = ("id", "created_at")


@admin.register(Relationship)
class RelationshipAdmin(admin.ModelAdmin):
    list_display = ("source_entity", "relationship_type", "target_entity", "status", "valid_from", "valid_to")
    list_filter = ("relationship_type", "status")
    search_fields = ("source_entity__name", "target_entity__name", "description")
    filter_horizontal = ("evidence",)
    readonly_fields = ("id", "created_at", "updated_at")



@admin.register(AnalysisRule)
class AnalysisRuleAdmin(admin.ModelAdmin):
    list_display = ("key", "name", "version", "default_severity", "is_active")
    list_filter = ("is_active", "default_severity")
    search_fields = ("key", "name", "purpose")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(AnalysisRun)
class AnalysisRunAdmin(admin.ModelAdmin):
    list_display = ("rule", "status", "records_examined", "alerts_created", "created_at")
    list_filter = ("status", "rule")
    readonly_fields = ("id", "created_at")


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("title", "rule", "severity", "status", "score", "created_at")
    list_filter = ("status", "severity", "rule")
    search_fields = ("title", "summary", "rationale")
    filter_horizontal = ("entities", "relationships", "evidence")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(AlertReviewEvent)
class AlertReviewEventAdmin(admin.ModelAdmin):
    list_display = ("alert", "reviewer", "previous_status", "new_status", "created_at")
    list_filter = ("previous_status", "new_status")
    search_fields = ("alert__title", "reviewer__username", "note")
    readonly_fields = ("id", "created_at")



@admin.register(InvestigationCase)
class InvestigationCaseAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "status", "priority", "classification", "assigned_to", "updated_at")
    list_filter = ("status", "priority", "classification")
    search_fields = ("reference", "title", "objective", "hypothesis")
    filter_horizontal = ("entities", "relationships", "alerts", "evidence")
    readonly_fields = ("id", "reference", "created_by", "created_at", "updated_at", "closed_at")


@admin.register(CaseNote)
class CaseNoteAdmin(admin.ModelAdmin):
    list_display = ("case", "author", "created_at")
    search_fields = ("case__reference", "body", "author__username")
    readonly_fields = ("id", "case", "author", "body", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CaseEvent)
class CaseEventAdmin(admin.ModelAdmin):
    list_display = ("case", "event_type", "actor", "created_at")
    list_filter = ("event_type",)
    search_fields = ("case__reference", "actor__username")
    readonly_fields = ("id", "case", "actor", "event_type", "details", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PublicRole)
class PublicRoleAdmin(admin.ModelAdmin):
    list_display = ("person", "role_name", "category", "organization", "valid_from", "valid_to", "status")
    list_filter = ("category", "status")
    search_fields = ("person__name", "organization__name", "role_name")
    filter_horizontal = ("evidence",)
    readonly_fields = (
        "id", "person", "organization", "role_name", "category",
        "appointment_type", "valid_from", "valid_to", "status", "primary_evidence",
        "metadata", "evidence", "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EntityResolutionCandidate)
class EntityResolutionCandidateAdmin(admin.ModelAdmin):
    list_display = ("entity_a", "entity_b", "identifier_type", "identifier_value", "confidence", "status", "reviewed_at")
    list_filter = ("status", "identifier_type")
    search_fields = ("entity_a__name", "entity_b__name", "identifier_value", "issuer")
    readonly_fields = (
        "id", "entity_a", "entity_b", "identifier_type", "identifier_value",
        "issuer", "evidence_a", "evidence_b", "confidence", "rationale",
        "status", "reviewed_by", "reviewed_at", "review_note", "created_at", "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EntityResolutionReviewEvent)
class EntityResolutionReviewEventAdmin(admin.ModelAdmin):
    list_display = ("candidate", "reviewer", "previous_status", "new_status", "created_at")
    list_filter = ("previous_status", "new_status")
    search_fields = ("candidate__entity_a__name", "candidate__entity_b__name", "reviewer__username")
    readonly_fields = ("id", "candidate", "reviewer", "previous_status", "new_status", "note", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
