from django.contrib.gis import admin

from damready.dams.models import County, Dam, NIDDam


@admin.register(NIDDam)
class NIDDamAdmin(admin.GISModelAdmin):
    list_display = ["nid_id", "name", "state", "county", "hazard_potential", "eap_prepared"]
    list_filter = ["state", "hazard_potential"]
    search_fields = ["nid_id", "name", "other_names", "county", "river"]
    readonly_fields = ["raw", "imported_at"]


@admin.register(County)
class CountyAdmin(admin.GISModelAdmin):
    list_display = ["name", "state", "geoid"]
    list_filter = ["state"]
    search_fields = ["name", "geoid"]


@admin.register(Dam)
class DamAdmin(admin.GISModelAdmin):
    list_display = ["name", "nid_id", "organization", "state", "county", "hazard_class"]
    list_filter = ["state", "hazard_class"]
    search_fields = ["name", "nid_id", "organization__name"]
    autocomplete_fields = ["organization"]
    raw_id_fields = ["nid_record"]
    filter_horizontal = ["downstream_counties"]
