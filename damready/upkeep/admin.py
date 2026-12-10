from django.contrib import admin

from damready.upkeep.models import AnnualReview, ContactConfirmation, Exercise


@admin.register(ContactConfirmation)
class ContactConfirmationAdmin(admin.ModelAdmin):
    list_display = ["contact", "status", "created_at", "sent_at", "responded_at"]
    list_filter = ["status"]
    search_fields = ["contact__name", "contact__agency"]
    readonly_fields = ["token"]
    raw_id_fields = ["contact", "confirmed_by"]


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ["plan", "kind", "status", "scheduled_for", "conducted_on"]
    list_filter = ["kind", "status"]
    raw_id_fields = ["plan", "logged_by"]


@admin.register(AnnualReview)
class AnnualReviewAdmin(admin.ModelAdmin):
    list_display = ["plan", "reviewed_on", "reviewed_by", "contacts_verified"]
    raw_id_fields = ["plan"]
