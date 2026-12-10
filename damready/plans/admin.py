from django.contrib import admin

from damready.plans.models import CallTreeNode, Contact, EmergencyActionPlan, PlanHolder, PlanRevision


class PlanHolderInline(admin.TabularInline):
    model = PlanHolder
    extra = 0


class PlanRevisionInline(admin.TabularInline):
    model = PlanRevision
    extra = 0
    readonly_fields = ["version", "revised_on", "summary", "revised_by", "pdf"]
    can_delete = False


@admin.register(EmergencyActionPlan)
class EmergencyActionPlanAdmin(admin.ModelAdmin):
    list_display = ["dam", "template_code", "status", "version", "effective_date", "updated_at"]
    list_filter = ["status", "template_code"]
    search_fields = ["dam__name", "dam__nid_id"]
    raw_id_fields = ["dam"]
    inlines = [PlanHolderInline, PlanRevisionInline]


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["name", "agency", "category", "phone_primary", "organization", "last_confirmed_at", "is_active"]
    list_filter = ["category", "is_active"]
    search_fields = ["name", "agency", "phone_primary", "email"]
    raw_id_fields = ["organization"]


@admin.register(CallTreeNode)
class CallTreeNodeAdmin(admin.ModelAdmin):
    list_display = ["plan", "level", "contact", "parent", "position"]
    list_filter = ["level"]
    raw_id_fields = ["plan", "contact", "parent"]
