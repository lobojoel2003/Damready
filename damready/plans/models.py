from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from damready.plans.state_template import StateTemplate, get_template, template_choices


class ContactCategory(models.TextChoices):
    OWNER = "owner", "Dam owner"
    OPERATOR = "operator", "Dam operator or tender"
    ENGINEER = "engineer", "Dam safety engineer"
    EMERGENCY_911 = "emergency_911", "911 / emergency dispatch"
    LOCAL_EMA = "local_ema", "County or local emergency management"
    STATE_EMA = "state_ema", "State emergency management"
    STATE_DAM_SAFETY = "state_dam_safety", "State dam safety program"
    NWS = "nws", "National Weather Service"
    LAW_ENFORCEMENT = "law_enforcement", "Sheriff or police"
    DOWNSTREAM = "downstream", "Downstream resident or business"
    UTILITY = "utility", "Road department or utility"
    CONTRACTOR = "contractor", "Contractor or equipment supplier"
    OTHER = "other", "Other"


class Contact(models.Model):
    """A person or agency the owner may need to call. Shared by all of an organization's plans."""

    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE, related_name="contacts")
    category = models.CharField(max_length=20, choices=ContactCategory.choices, default=ContactCategory.OTHER)
    name = models.CharField(max_length=200, help_text="Person or desk, e.g. 'Duty officer'.")
    title = models.CharField("Role or title", max_length=200, blank=True)
    agency = models.CharField("Agency or company", max_length=200, blank=True)
    phone_primary = models.CharField("Primary phone", max_length=40)
    phone_secondary = models.CharField("Alternate phone", max_length=40, blank=True)
    email = models.EmailField(blank=True, help_text="Used to send the yearly confirmation request.")
    available_24h = models.BooleanField("Answers 24 hours", default=False)
    notes = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    last_confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.agency})" if self.agency else self.name

    @property
    def display_name(self) -> str:
        return str(self)

    @property
    def confirmation_age_days(self) -> int | None:
        if not self.last_confirmed_at:
            return None
        return (timezone.now() - self.last_confirmed_at).days

    @property
    def is_confirmation_due(self) -> bool:
        if not self.last_confirmed_at:
            return True
        return timezone.now() - self.last_confirmed_at > timedelta(days=settings.DAMREADY_CONTACT_CONFIRM_DAYS)


class EmergencyActionPlan(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        ARCHIVED = "archived", "Archived"

    dam = models.ForeignKey("dams.Dam", on_delete=models.CASCADE, related_name="plans")
    template_code = models.CharField("State template", max_length=20, default="FEMA", choices=template_choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    version = models.PositiveIntegerField(default=0, help_text="Published revision number.")
    effective_date = models.DateField(null=True, blank=True)
    prepared_by = models.CharField(max_length=200, blank=True)
    section_text = models.JSONField(default=dict, blank=True)
    level_actions = models.JSONField(default=dict, blank=True)
    termination_text = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["dam__name", "-created_at"]
        verbose_name = "emergency action plan"

    def __str__(self) -> str:
        return f"EAP for {self.dam}"

    def get_absolute_url(self) -> str:
        return reverse("plans:detail", args=[self.pk])

    @property
    def organization(self):
        return self.dam.organization

    @property
    def template(self) -> StateTemplate:
        return get_template(self.template_code)

    @property
    def version_label(self) -> str:
        return f"Revision {self.version}" if self.version else "Unpublished draft"

    def text_for(self, section_id: str) -> str:
        custom = (self.section_text or {}).get(section_id, "").strip()
        if custom:
            return custom
        section = self.template.section(section_id)
        default = section.default if section else ""
        return default.replace("{dam}", self.dam.name)

    def actions_for(self, level_code: str) -> list[str]:
        custom = (self.level_actions or {}).get(level_code, "").strip()
        if custom:
            return [line.strip().lstrip("-• ").strip() for line in custom.splitlines() if line.strip()]
        level = self.template.level(level_code)
        return list(level.default_actions) if level else []

    def termination(self) -> str:
        return self.termination_text.strip() or self.template.termination_default

    def call_tree(self, level_code: str) -> list[dict]:
        """Nested call-down tree for one level: [{node, contact, children: [...]}, ...]."""
        nodes = list(self.call_nodes.filter(level=level_code).select_related("contact").order_by("position", "pk"))
        by_parent: dict[int | None, list[CallTreeNode]] = {}
        for node in nodes:
            by_parent.setdefault(node.parent_id, []).append(node)

        def build(parent_id: int | None, depth: int = 0) -> list[dict]:
            if depth > 20:
                return []
            return [
                {"node": n, "contact": n.contact, "children": build(n.pk, depth + 1)}
                for n in by_parent.get(parent_id, [])
            ]

        return build(None)

    def contacts_in_plan(self):
        ids = self.call_nodes.values_list("contact_id", flat=True)
        return Contact.objects.filter(pk__in=ids).order_by("category", "name")


class CallTreeNode(models.Model):
    """One box in a call-down flowchart: ``contact`` is called by ``parent``'s contact."""

    plan = models.ForeignKey(EmergencyActionPlan, on_delete=models.CASCADE, related_name="call_nodes")
    level = models.CharField(max_length=20, help_text="Severity code: nonfailure, potential or imminent.")
    contact = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="call_nodes")
    parent = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="children")
    position = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=200, blank=True, help_text="e.g. 'If no answer in 10 minutes, call next.'")

    class Meta:
        ordering = ["plan", "level", "position"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "level", "contact"], name="unique_contact_per_flowchart")
        ]

    def __str__(self) -> str:
        return f"{self.plan} {self.level}: {self.contact}"


class PlanHolder(models.Model):
    """Someone who holds a copy of the plan (the distribution list)."""

    plan = models.ForeignKey(EmergencyActionPlan, on_delete=models.CASCADE, related_name="holders")
    name = models.CharField(max_length=200)
    organization = models.CharField(max_length=200, blank=True)
    location = models.CharField(max_length=200, blank=True, help_text="Where the copy is kept.")
    copies = models.PositiveSmallIntegerField(default=1)
    provided_on = models.DateField(null=True, blank=True)
    revision_held = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


def revision_upload_to(instance: PlanRevision, filename: str) -> str:
    return f"plans/{instance.plan_id}/revisions/rev-{instance.version}-{filename}"


class PlanRevision(models.Model):
    """A published version of the plan. A PDF snapshot is kept for the record."""

    plan = models.ForeignKey(EmergencyActionPlan, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField()
    revised_on = models.DateField(default=timezone.localdate)
    summary = models.TextField()
    revised_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    pdf = models.FileField(upload_to=revision_upload_to, blank=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["plan", "version"], name="unique_plan_revision")]

    def __str__(self) -> str:
        return f"{self.plan} revision {self.version}"
