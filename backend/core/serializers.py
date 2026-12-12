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
