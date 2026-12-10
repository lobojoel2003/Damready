from django.contrib.gis import admin

from damready.inundation.models import AtRiskFeature, InundationMap


@admin.register(InundationMap)
class InundationMapAdmin(admin.GISModelAdmin):
    list_display = ["name", "plan", "source", "scenario", "created_at"]
    list_filter = ["source", "scenario"]
    raw_id_fields = ["plan"]


@admin.register(AtRiskFeature)
class AtRiskFeatureAdmin(admin.GISModelAdmin):
    list_display = ["name", "kind", "plan", "arrival_minutes", "occupants"]
    list_filter = ["kind"]
    search_fields = ["name", "address"]
    raw_id_fields = ["plan", "contact"]
