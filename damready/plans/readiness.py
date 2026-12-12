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

    checks.append(exercise_check(plan, today))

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


def exercise_check(plan: EmergencyActionPlan, today) -> Check:
    """Are the exercises the state template requires on schedule?

    Each requirement (e.g. a drill every year, a tabletop every 5 years) is met
    by a completed exercise of that kind or a bigger one within its interval.
    """
    from damready.upkeep.services import satisfies

    exercises = list(plan.exercises.exclude(status="cancelled"))
    overdue = [e for e in exercises if e.status == "scheduled" and e.scheduled_for < today]
    missing = []
    for requirement in plan.template.exercises:
        window = timedelta(days=365 * int(requirement["every_years"]) + 1)
        if not any(
            e.status == "completed" and e.conducted_on and today - e.conducted_on <= window
            and satisfies(e.kind, requirement["kind"])
            for e in exercises
        ):  # fmt: skip
            missing.append(requirement.get("label") or requirement["kind"])
    upcoming = sorted((e for e in exercises if e.status == "scheduled" and e.scheduled_for >= today),
                      key=lambda e: e.scheduled_for)  # fmt: skip
    if overdue:
        detail = "A scheduled exercise is overdue"
    elif missing:
        detail = f"Due: {'; '.join(missing)}"
        if upcoming:
            detail += f" (scheduled {upcoming[0].scheduled_for:%b %-d, %Y})"
    else:
        last = max((e.conducted_on for e in exercises if e.status == "completed" and e.conducted_on), default=None)
        detail = f"Last held {last:%b %-d, %Y}" if last else "No exercise is required yet"
    return Check(
        "exercises",
        "Exercises on schedule",
        not overdue and not missing,
        detail,
        reverse("upkeep:overview", args=[plan.pk]),
        "upkeep",
    )


def readiness_score(checks: list[Check]) -> int:
    return round(100 * sum(c.ok for c in checks) / len(checks)) if checks else 0
