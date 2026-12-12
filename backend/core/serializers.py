from rest_framework import serializers
from .models import Evidence, IngestionRun, Source

class SourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Source
        fields = ["id", "name", "publisher", "description", "base_url", "access_method", "terms_reviewed", "status", "expected_frequency", "last_success_at", "created_at", "updated_at"]
        read_only_fields = ["id", "last_success_at", "created_at", "updated_at"]

class IngestionRunSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="source.name", read_only=True)

    class Meta:
        model = IngestionRun
        fields = ["id", "source", "source_name", "status", "started_at", "finished_at", "records_seen", "records_created", "error_summary", "connector_version", "created_at"]
        read_only_fields = ["id", "created_at"]

class EvidenceSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="source.name", read_only=True)

    class Meta:
        model = Evidence
        fields = ["id", "source", "source_name", "ingestion_run", "external_id", "source_url", "collected_at", "source_published_at", "sha256", "mime_type", "byte_size", "storage_key", "metadata", "created_at"]
        read_only_fields = ["id", "created_at"]


from .models import Entity, EntityIdentifier, Relationship


class EntitySerializer(serializers.ModelSerializer):
    municipality_name = serializers.CharField(source="municipality.name", read_only=True)
    state_abbreviation = serializers.CharField(source="state.abbreviation", read_only=True)

    class Meta:
        model = Entity
        fields = [
            "id", "entity_type", "name", "description", "municipality",
            "municipality_name", "state", "state_abbreviation",
            "source_evidence", "is_active", "created_at", "updated_at",
        ]
        read_only_fields = fields


class EntityIdentifierSerializer(serializers.ModelSerializer):
    entity_name = serializers.CharField(source="entity.name", read_only=True)
    evidence_hash = serializers.CharField(source="source_evidence.sha256", read_only=True)

    class Meta:
        model = EntityIdentifier
        fields = [
            "id", "entity", "entity_name", "identifier_type", "value",
            "issuer", "source_evidence", "evidence_hash",
            "valid_from", "valid_to", "created_at",
        ]
        read_only_fields = fields


class RelationshipSerializer(serializers.ModelSerializer):
    source_entity_name = serializers.CharField(source="source_entity.name", read_only=True)
    target_entity_name = serializers.CharField(source="target_entity.name", read_only=True)
    evidence_hashes = serializers.SlugRelatedField(
        source="evidence", many=True, read_only=True, slug_field="sha256",
    )

    class Meta:
        model = Relationship
        fields = [
            "id", "source_entity", "source_entity_name", "target_entity",
            "target_entity_name", "relationship_type", "description",
            "valid_from", "valid_to", "status", "evidence",
            "evidence_hashes", "created_at", "updated_at",
        ]
        read_only_fields = fields


from .models import Alert, AlertReviewEvent, AnalysisRule, AnalysisRun


class AnalysisRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnalysisRule
        fields = [
            "id", "key", "name", "version", "purpose", "method",
            "limitations", "default_severity", "parameters", "is_active",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class AnalysisRunSerializer(serializers.ModelSerializer):
    rule_key = serializers.CharField(source="rule.key", read_only=True)

    class Meta:
        model = AnalysisRun
        fields = [
            "id", "rule", "rule_key", "status", "parameters",
            "records_examined", "alerts_created", "error_summary",
            "started_at", "finished_at", "created_at",
        ]
        read_only_fields = fields


class AlertReviewEventSerializer(serializers.ModelSerializer):
    reviewer_username = serializers.CharField(source="reviewer.username", read_only=True)

    class Meta:
        model = AlertReviewEvent
        fields = [
            "id", "alert", "reviewer", "reviewer_username",
            "previous_status", "new_status", "note", "created_at",
        ]
        read_only_fields = fields


class AlertSerializer(serializers.ModelSerializer):
    rule_key = serializers.CharField(source="rule.key", read_only=True)
    evidence_hashes = serializers.SlugRelatedField(
        source="evidence", many=True, read_only=True, slug_field="sha256",
    )
    review_events = AlertReviewEventSerializer(many=True, read_only=True)

    class Meta:
        model = Alert
        fields = [
            "id", "rule", "rule_key", "analysis_run", "title", "summary",
            "rationale", "limitations", "severity", "score", "status",
            "entities", "relationships", "evidence", "evidence_hashes",
            "review_events", "created_at", "updated_at",
        ]
        read_only_fields = fields
