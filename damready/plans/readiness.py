"""How complete and current is a plan? Drives the dashboard checklist."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from damready.plans.models import ContactCategory, EmergencyActionPlan


@dataclass(frozen=True)
class Check:
    key: str
    label: str
    ok: bool
    detail: str
    url: str
    group: str  # "build" (writing the plan) or "upkeep" (keeping it current)


REQUIRED_ROLES = (
    (ContactCategory.OWNER, ContactCategory.OPERATOR),
    (ContactCategory.EMERGENCY_911, ContactCategory.LOCAL_EMA),
    (ContactCategory.STATE_DAM_SAFETY,),
)


def plan_checks(plan: EmergencyActionPlan) -> list[Check]:
    dam = plan.dam
    today = timezone.localdate()
    year_ago = today - timedelta(days=365)
    checks: list[Check] = []

    missing = [
        label for label, value in (("directions", dam.directions), ("description", dam.description)) if not value
    ]
    checks.append(
        Check(
            "dam",
            "Dam details",
            not missing and dam.hazard_class != "undetermined",
            "Complete" if not missing else f"Add {' and '.join(missing)}",
            reverse("dams:edit", args=[dam.pk]),
            "build",
        )
    )

    categories = set(plan.organization.contacts.filter(is_active=True).values_list("category", flat=True))
    missing_roles = [
        " or ".join(ContactCategory(c).label for c in group)
        for group in REQUIRED_ROLES
        if not categories.intersection(group)
    ]
    checks.append(
        Check(
            "contacts",
            "Key contacts",
            not missing_roles,
            "Owner, emergency services and state agency listed"
            if not missing_roles
            else f"Add: {'; '.join(missing_roles)}",
            reverse("plans:contacts", args=[plan.pk]),
            "build",
        )
    )

    counts = {code: plan.call_nodes.filter(level=code).count() for code in plan.template.level_codes}
    empty = [plan.template.level(code).short for code, n in counts.items() if n < 2]
    checks.append(
        Check(
            "flowcharts",
            "Call-down flowcharts",
            not empty,
            "All levels built" if not empty else f"Build: {', '.join(empty)}",
            reverse("plans:calltree", args=[plan.pk, plan.template.level_codes[0]]),
            "build",
        )
    )

    maps = plan.inundation_maps.count()
    checks.append(
        Check(
            "map",
            "Inundation map",
            maps > 0,
            f"{maps} flood scenario{'s' if maps != 1 else ''} imported" if maps else "Import from DSS-WISE Lite",
            reverse("inundation:editor", args=[plan.pk]),
            "build",
        )
    )

    features = plan.at_risk_features.count()
    checks.append(
        Check(
            "at_risk",
            "Homes and roads at risk",
            features > 0,
            f"{features} marked" if features else "Mark homes, roads and crossings in the flood area",
            reverse("inundation:editor", args=[plan.pk]),
            "build",
        )
    )

    checks.append(
        Check(
            "published",
            "Published revision",
            plan.version > 0 and plan.status == EmergencyActionPlan.Status.ACTIVE,
            plan.version_label if plan.version else "Publish to start the yearly upkeep cycle",
            reverse("plans:publish", args=[plan.pk]),
            "build",
        )
    )

    contacts = list(plan.contacts_in_plan())
    stale = [c for c in contacts if c.is_confirmation_due]
    checks.append(
        Check(
            "confirmed",
            "Phone numbers confirmed this year",
            bool(contacts) and not stale,
            f"{len(stale)} of {len(contacts)} need confirming" if stale else f"All {len(contacts)} confirmed",
            reverse("upkeep:overview", args=[plan.pk]),
            "upkeep",
        )
    )

    exercises = plan.exercises.all()
    recent = exercises.filter(status="completed", conducted_on__gte=year_ago).order_by("-conducted_on").first()
    overdue = exercises.filter(status="scheduled", scheduled_for__lt=today).exists()
    upcoming = exercises.filter(status="scheduled", scheduled_for__gte=today).order_by("scheduled_for").first()
    if recent and not overdue:
        detail = f"Last held {recent.conducted_on:%b %-d, %Y}"
    elif overdue:
        detail = "A scheduled exercise is overdue"
    elif upcoming:
        detail = f"Next: {upcoming.get_kind_display().lower()} on {upcoming.scheduled_for:%b %-d, %Y}"
    else:
        detail = "Schedule this year's drill"
    checks.append(
        Check("drill", "Drill in the last 12 months", bool(recent) and not overdue, detail,
              reverse("upkeep:overview", args=[plan.pk]), "upkeep")
    )  # fmt: skip

    review = plan.annual_reviews.filter(reviewed_on__gte=year_ago).first()
    checks.append(
        Check(
            "review",
            "Annual review",
            review is not None,
            f"Reviewed {review.reviewed_on:%b %-d, %Y}" if review else "Record this year's review",
            reverse("upkeep:overview", args=[plan.pk]),
            "upkeep",
        )
    )
    return checks


def readiness_score(checks: list[Check]) -> int:
    return round(100 * sum(c.ok for c in checks) / len(checks)) if checks else 0
