"""Keep plans alive: yearly contact confirmation, drill scheduling and reminders.

``run_upkeep`` is idempotent and meant to run once a day
(``manage.py damready_upkeep``, from cron, a systemd timer or the
``upkeep`` service in docker-compose.yml).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models import Exists, OuterRef, Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from damready.core.models import Membership
from damready.plans.models import Contact, EmergencyActionPlan
from damready.upkeep.models import CONFIRMATION_VALID_DAYS, ContactConfirmation, Exercise

log = logging.getLogger(__name__)

EXERCISE_RANK = {
    Exercise.Kind.ORIENTATION: 1,
    Exercise.Kind.DRILL: 2,
    Exercise.Kind.TABLETOP: 3,
    Exercise.Kind.FUNCTIONAL: 4,
    Exercise.Kind.FULL_SCALE: 5,
}


@dataclass
class UpkeepReport:
    confirmations_sent: int = 0
    confirmations_manual: int = 0
    confirmations_expired: int = 0
    exercises_scheduled: int = 0
    reminders_sent: int = 0
    notes: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.confirmations_sent} confirmation emails sent, {self.confirmations_manual} contacts to call, "
            f"{self.confirmations_expired} expired, {self.exercises_scheduled} exercises scheduled, "
            f"{self.reminders_sent} reminders sent"
        )


def confirmation_url(confirmation: ContactConfirmation) -> str:
    return settings.DAMREADY_SITE_URL + reverse("confirm:contact", args=[confirmation.token])


def plans_in_service():
    return EmergencyActionPlan.objects.filter(status=EmergencyActionPlan.Status.ACTIVE)


def contacts_due_for_confirmation(now=None):
    now = now or timezone.now()
    cutoff = now - timedelta(days=settings.DAMREADY_CONTACT_CONFIRM_DAYS)
    recent = now - timedelta(days=settings.DAMREADY_CONTACT_RESEND_DAYS)
    open_request = ContactConfirmation.objects.filter(
        contact=OuterRef("pk"),
        status__in=[ContactConfirmation.Status.PENDING, ContactConfirmation.Status.MANUAL],
        created_at__gte=recent,
    )
    in_service = Q(call_nodes__plan__status=EmergencyActionPlan.Status.ACTIVE) | Q(
        at_risk_features__plan__status=EmergencyActionPlan.Status.ACTIVE
    )
    return (
        Contact.objects.filter(is_active=True)
        .filter(in_service)
        .filter(Q(last_confirmed_at__isnull=True) | Q(last_confirmed_at__lt=cutoff))
        .exclude(Exists(open_request))
        .distinct()
    )


def dams_for_contact(contact: Contact) -> list[str]:
    names = set(
        EmergencyActionPlan.objects.filter(
            Q(call_nodes__contact=contact) | Q(at_risk_features__contact=contact)
        ).values_list("dam__name", flat=True)
    )
    return sorted(names)


def request_confirmation(contact: Contact, *, now=None) -> ContactConfirmation:
    """Create a confirmation request and email it (or mark it for a phone call)."""
    now = now or timezone.now()
    confirmation = ContactConfirmation.objects.create(
        contact=contact,
        phone_on_file=contact.phone_primary,
        alt_phone_on_file=contact.phone_secondary,
        email_on_file=contact.email,
    )
    if not contact.email:
        confirmation.status = ContactConfirmation.Status.MANUAL
        confirmation.save(update_fields=["status"])
        return confirmation
    context = {
        "contact": contact,
        "organization": contact.organization,
        "dams": dams_for_contact(contact),
        "url": confirmation_url(confirmation),
        "valid_days": CONFIRMATION_VALID_DAYS,
    }
    send_mail(
        subject=f"Please confirm your emergency contact details for {contact.organization}",
        message=render_to_string("upkeep/email/confirm_contact.txt", context),
        html_message=render_to_string("upkeep/email/confirm_contact.html", context),
        from_email=None,
        recipient_list=[contact.email],
    )
    confirmation.sent_at = now
    confirmation.save(update_fields=["sent_at"])
    return confirmation


def apply_response(
    confirmation: ContactConfirmation,
    *,
    phone_primary: str,
    phone_secondary: str = "",
    email: str = "",
    note: str = "",
    user=None,
    now=None,
) -> ContactConfirmation:
    """Record a contact's reply and update the contact when details changed."""
    now = now or timezone.now()
    contact = confirmation.contact
    phone_primary = phone_primary.strip() or contact.phone_primary
    changed = (
        phone_primary != contact.phone_primary
        or phone_secondary.strip() != contact.phone_secondary
        or (email.strip() and email.strip().lower() != contact.email.lower())
    )
    confirmation.submitted_phone_primary = phone_primary
    confirmation.submitted_phone_secondary = phone_secondary.strip()
    confirmation.submitted_email = email.strip()
    confirmation.submitted_note = note.strip()[:500]
    confirmation.responded_at = now
    confirmation.confirmed_by = user
    confirmation.status = ContactConfirmation.Status.UPDATED if changed else ContactConfirmation.Status.CONFIRMED
    confirmation.save()
    contact.phone_primary = phone_primary
    contact.phone_secondary = phone_secondary.strip()
    if email.strip():
        contact.email = email.strip()
    contact.last_confirmed_at = now
    contact.save()
    return confirmation


def confirm_by_owner(contact: Contact, user, *, now=None) -> ContactConfirmation:
    """The owner called the contact and confirmed the details on file."""
    confirmation = ContactConfirmation.objects.create(
        contact=contact,
        phone_on_file=contact.phone_primary,
        alt_phone_on_file=contact.phone_secondary,
        email_on_file=contact.email,
    )
    return apply_response(
        confirmation,
        phone_primary=contact.phone_primary,
        phone_secondary=contact.phone_secondary,
        email=contact.email,
        note="Confirmed by the owner by phone.",
        user=user,
        now=now,
    )


def expire_confirmations(now=None) -> int:
    now = now or timezone.now()
    cutoff = now - timedelta(days=CONFIRMATION_VALID_DAYS)
    return ContactConfirmation.objects.filter(status=ContactConfirmation.Status.PENDING, created_at__lt=cutoff).update(
        status=ContactConfirmation.Status.EXPIRED
    )


def satisfies(kind: str, required: str) -> bool:
    return EXERCISE_RANK.get(kind, 0) >= EXERCISE_RANK.get(required, 99)


def next_exercise_date(plan: EmergencyActionPlan, required: str, every_years: int, today: date) -> date | None:
    """When the next exercise of this kind is due, or None if one is already scheduled."""
    exercises = list(plan.exercises.exclude(status=Exercise.Status.CANCELLED))
    if any(e.status == Exercise.Status.SCHEDULED and satisfies(e.kind, required) for e in exercises):
        return None
    completed = [
        e.conducted_on
        for e in exercises
        if e.status == Exercise.Status.COMPLETED and e.conducted_on and satisfies(e.kind, required)
    ]
    if completed:
        last = max(completed)
        try:
            due = last.replace(year=last.year + every_years)
        except ValueError:  # 29 February
            due = last.replace(year=last.year + every_years, day=28)
    else:
        due = today + timedelta(days=30)
    return max(due, today + timedelta(days=14))


def schedule_exercises(plan: EmergencyActionPlan, today: date | None = None) -> list[Exercise]:
    today = today or timezone.localdate()
    created = []
    for requirement in plan.template.exercises:
        kind = requirement["kind"]
        due = next_exercise_date(plan, kind, int(requirement["every_years"]), today)
        if due is None:
            continue
        created.append(
            Exercise.objects.create(
                plan=plan,
                kind=kind,
                scheduled_for=due,
                auto_scheduled=True,
                scenario=requirement.get("label", ""),
            )
        )
    return created


def plan_editors_emails(plan: EmergencyActionPlan) -> list[str]:
    user_ids = Membership.objects.filter(
        organization=plan.organization, role__in=[Membership.Role.ADMIN, Membership.Role.EDITOR]
    ).values_list("user_id", flat=True)
    users = get_user_model().objects.filter(pk__in=user_ids, is_active=True).exclude(email="")
    return sorted({u.email for u in users})


def send_exercise_reminders(today: date | None = None) -> int:
    today = today or timezone.localdate()
    sent = 0
    upcoming = Exercise.objects.filter(
        status=Exercise.Status.SCHEDULED, plan__status=EmergencyActionPlan.Status.ACTIVE
    ).select_related("plan__dam__organization")
    for exercise in upcoming:
        days = (exercise.scheduled_for - today).days
        key = "overdue" if days < 0 else str(days)
        if key in exercise.reminders_sent or (days >= 0 and days not in settings.DAMREADY_DRILL_REMINDER_DAYS):
            continue
        recipients = plan_editors_emails(exercise.plan)
        if not recipients:
            continue
        context = {
            "exercise": exercise,
            "plan": exercise.plan,
            "days": days,
            "overdue": days < 0,
            "url": settings.DAMREADY_SITE_URL + reverse("upkeep:overview", args=[exercise.plan.pk]),
        }
        subject = (
            f"Overdue: {exercise.get_kind_display().lower()} for {exercise.plan.dam}"
            if days < 0
            else f"{exercise.get_kind_display()} for {exercise.plan.dam} in {days} day{'s' if days != 1 else ''}"
        )
        send_mail(
            subject=subject,
            message=render_to_string("upkeep/email/exercise_reminder.txt", context),
            from_email=None,
            recipient_list=recipients,
        )
        exercise.reminders_sent = [*exercise.reminders_sent, key]
        exercise.save(update_fields=["reminders_sent", "updated_at"])
        sent += 1
    return sent


def run_upkeep(now=None, *, dry_run: bool = False) -> UpkeepReport:
    now = now or timezone.now()
    today = timezone.localdate(now)
    report = UpkeepReport()
    due = list(contacts_due_for_confirmation(now))
    if dry_run:
        report.notes.append(f"{len(due)} contacts are due for confirmation")
        return report
    report.confirmations_expired = expire_confirmations(now)
    for contact in due:
        confirmation = request_confirmation(contact, now=now)
        if confirmation.status == ContactConfirmation.Status.MANUAL:
            report.confirmations_manual += 1
        else:
            report.confirmations_sent += 1
    for plan in plans_in_service():
        report.exercises_scheduled += len(schedule_exercises(plan, today))
    report.reminders_sent = send_exercise_reminders(today)
    log.info("Upkeep: %s", report.summary())
    return report
