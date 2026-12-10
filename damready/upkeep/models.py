from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

CONFIRMATION_VALID_DAYS = 60


class ContactConfirmation(models.Model):
    """A yearly request asking a contact to confirm their phone number."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for reply"
        CONFIRMED = "confirmed", "Confirmed unchanged"
        UPDATED = "updated", "Confirmed with changes"
        MANUAL = "manual", "No email: call to confirm"
        EXPIRED = "expired", "Expired without reply"

    contact = models.ForeignKey("plans.Contact", on_delete=models.CASCADE, related_name="confirmations")
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    phone_on_file = models.CharField(max_length=40, blank=True)
    alt_phone_on_file = models.CharField(max_length=40, blank=True)
    email_on_file = models.EmailField(blank=True)
    submitted_phone_primary = models.CharField(max_length=40, blank=True)
    submitted_phone_secondary = models.CharField(max_length=40, blank=True)
    submitted_email = models.EmailField(blank=True)
    submitted_note = models.CharField(max_length=500, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Set when the owner confirmed by phone instead of the contact replying.",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.contact} ({self.get_status_display()})"

    @property
    def expires_at(self):
        return (self.sent_at or self.created_at) + timedelta(days=CONFIRMATION_VALID_DAYS)

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.PENDING and timezone.now() < self.expires_at


class Exercise(models.Model):
    """A drill, tabletop or other exercise of the plan, scheduled and then logged."""

    class Kind(models.TextChoices):
        ORIENTATION = "orientation", "Orientation seminar"
        DRILL = "drill", "Drill"
        TABLETOP = "tabletop", "Tabletop exercise"
        FUNCTIONAL = "functional", "Functional exercise"
        FULL_SCALE = "full_scale", "Full-scale exercise"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    plan = models.ForeignKey("plans.EmergencyActionPlan", on_delete=models.CASCADE, related_name="exercises")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.DRILL)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    scheduled_for = models.DateField()
    conducted_on = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    facilitator = models.CharField(max_length=200, blank=True)
    participants = models.TextField(blank=True, help_text="Names and agencies, one per line.")
    scenario = models.TextField(blank=True, help_text="What emergency was practised.")
    findings = models.TextField(blank=True, help_text="What worked and what did not.")
    follow_up = models.TextField(blank=True, help_text="Changes to make to the plan, and who will make them.")
    auto_scheduled = models.BooleanField(default=False)
    reminders_sent = models.JSONField(default=list, blank=True)
    logged_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-scheduled_for"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} on {self.conducted_on or self.scheduled_for}"

    @property
    def date(self):
        return self.conducted_on or self.scheduled_for

    @property
    def is_overdue(self) -> bool:
        return self.status == self.Status.SCHEDULED and self.scheduled_for < timezone.localdate()


class AnnualReview(models.Model):
    """The owner's yearly review of the plan, as state inspectors expect to see."""

    plan = models.ForeignKey("plans.EmergencyActionPlan", on_delete=models.CASCADE, related_name="annual_reviews")
    reviewed_on = models.DateField(default=timezone.localdate)
    reviewed_by = models.CharField(max_length=200)
    contacts_verified = models.BooleanField(default=False)
    maps_current = models.BooleanField("Inundation maps still current", default=False)
    changes_made = models.TextField(blank=True)
    submitted_to_agency_on = models.DateField("Sent to the state on", null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_on"]

    def __str__(self) -> str:
        return f"Annual review {self.reviewed_on}"
