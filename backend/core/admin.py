from django.contrib import admin

from .models import Evidence, IngestionRun, Municipality, Source, State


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
