import io
from datetime import date, timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from damready.plans import calltree
from damready.upkeep import services
from damready.upkeep.models import ContactConfirmation, Exercise


@pytest.fixture
def active_plan(plan, contacts):
    calltree.save_tree(
        plan,
        "imminent",
        [
            {
                "contact": contacts["owner"].pk,
                "children": [{"contact": contacts["ema"].pk}, {"contact": contacts["nws"].pk}],
            }
        ],
    )
    plan.status = plan.Status.ACTIVE
    plan.version = 1
    plan.save()
    return plan


def test_only_contacts_in_active_plans_are_due(plan, contacts):
    calltree.save_tree(plan, "nonfailure", [{"contact": contacts["owner"].pk}])
    assert list(services.contacts_due_for_confirmation()) == []  # plan is a draft
    plan.status = plan.Status.ACTIVE
    plan.save()
    assert list(services.contacts_due_for_confirmation()) == [contacts["owner"]]


def test_recently_confirmed_contacts_are_not_due(active_plan, contacts):
    contacts["owner"].last_confirmed_at = timezone.now() - timedelta(days=30)
    contacts["owner"].save()
    contacts["ema"].last_confirmed_at = timezone.now() - timedelta(days=400)
    contacts["ema"].save()
    due = set(services.contacts_due_for_confirmation())
    assert due == {contacts["ema"], contacts["nws"]}


def test_run_upkeep_emails_and_flags_manual_contacts(active_plan, contacts):
    report = services.run_upkeep()
    assert report.confirmations_sent == 2  # owner and EMA have email
    assert report.confirmations_manual == 1  # NWS has none
    assert {m.to[0] for m in mail.outbox if "confirm" in m.subject.lower()} == {
        "harold@example.org",
        "ema@example.gov",
    }
    message = next(m for m in mail.outbox if m.to == ["harold@example.org"])
    confirmation = ContactConfirmation.objects.get(contact=contacts["owner"])
    assert f"https://damready.test/confirm/{confirmation.token}/" in message.body
    assert "Willow Creek Dam" in message.body
    assert message.alternatives  # HTML version
    # running again does not re-send open requests
    mail.outbox.clear()
    again = services.run_upkeep()
    assert again.confirmations_sent == 0 and again.confirmations_manual == 0


def test_run_upkeep_schedules_exercises_once(active_plan):
    active_plan.template_code = "FEMA"  # annual drill and five-yearly tabletop
    active_plan.save()
    report = services.run_upkeep()
    assert report.exercises_scheduled == 2  # annual drill + tabletop
    kinds = set(active_plan.exercises.values_list("kind", flat=True))
    assert kinds == {"drill", "tabletop"}
    assert services.run_upkeep().exercises_scheduled == 0


def test_dry_run_sends_nothing(active_plan):
    report = services.run_upkeep(dry_run=True)
    assert "3 contacts are due" in report.notes[0]
    assert not mail.outbox
    assert not ContactConfirmation.objects.exists()


def test_next_exercise_date_follows_last_completed(plan):
    today = date(2026, 12, 10)
    Exercise.objects.create(
        plan=plan, kind="tabletop", status="completed", scheduled_for=date(2026, 3, 1), conducted_on=date(2026, 3, 1)
    )
    # a tabletop satisfies the annual drill requirement too
    assert services.next_exercise_date(plan, "drill", 1, today) == date(2027, 3, 1)
    assert services.next_exercise_date(plan, "tabletop", 5, today) == date(2031, 3, 1)
    # overdue requirements are scheduled soon, not in the past
    assert services.next_exercise_date(plan, "full_scale", 1, today) == today + timedelta(days=30)


def test_leap_day_exercise(plan):
    Exercise.objects.create(
        plan=plan, kind="drill", status="completed", scheduled_for=date(2024, 2, 29), conducted_on=date(2024, 2, 29)
    )
    assert services.next_exercise_date(plan, "drill", 1, date(2024, 3, 1)) == date(2025, 2, 28)


def test_scheduled_exercise_blocks_new_one(plan):
    Exercise.objects.create(plan=plan, kind="drill", scheduled_for=date(2027, 1, 1))
    assert services.next_exercise_date(plan, "drill", 1, date(2026, 12, 10)) is None
    assert services.next_exercise_date(plan, "tabletop", 5, date(2026, 12, 10)) is not None


def test_exercise_reminders(active_plan, user, settings):
    today = timezone.localdate()
    upcoming = Exercise.objects.create(plan=active_plan, kind="drill", scheduled_for=today + timedelta(days=7))
    overdue = Exercise.objects.create(plan=active_plan, kind="tabletop", scheduled_for=today - timedelta(days=3))
    Exercise.objects.create(
        plan=active_plan, kind="drill", scheduled_for=today + timedelta(days=12)
    )  # not a reminder day
    assert services.send_exercise_reminders(today) == 2
    subjects = sorted(m.subject for m in mail.outbox)
    assert subjects[0].startswith("Drill for Willow Creek Dam in 7 days")
    assert subjects[1].startswith("Overdue: tabletop exercise")
    assert mail.outbox[0].to == ["owner@example.org"]
    upcoming.refresh_from_db()
    overdue.refresh_from_db()
    assert upcoming.reminders_sent == ["7"] and overdue.reminders_sent == ["overdue"]
    assert services.send_exercise_reminders(today) == 0


def test_apply_response_records_changes(contacts):
    owner = contacts["owner"]
    confirmation = services.request_confirmation(owner)
    services.apply_response(confirmation, phone_primary="(608) 555-0199", phone_secondary="", email="")
    confirmation.refresh_from_db()
    owner.refresh_from_db()
    assert confirmation.status == ContactConfirmation.Status.UPDATED
    assert confirmation.phone_on_file == "(608) 555-0142"
    assert owner.phone_primary == "(608) 555-0199"
    assert owner.last_confirmed_at is not None
    assert not owner.is_confirmation_due


def test_confirm_by_owner(contacts, user):
    confirmation = services.confirm_by_owner(contacts["nws"], user)
    assert confirmation.status == ContactConfirmation.Status.CONFIRMED
    assert confirmation.confirmed_by == user


def test_expire_confirmations(contacts):
    confirmation = services.request_confirmation(contacts["owner"])
    ContactConfirmation.objects.filter(pk=confirmation.pk).update(created_at=timezone.now() - timedelta(days=90))
    assert services.expire_confirmations() == 1
    confirmation.refresh_from_db()
    assert confirmation.status == ContactConfirmation.Status.EXPIRED


def test_public_confirmation_page_confirm(client, active_plan, contacts):
    confirmation = services.request_confirmation(contacts["owner"])
    url = reverse("confirm:contact", args=[confirmation.token])
    page = client.get(url)
    assert page.status_code == 200
    assert b"Willow Creek Dam" in page.content and b"(608) 555-0142" in page.content
    done = client.post(url, {"confirm": "1"})
    assert b"Thank you" in done.content
    confirmation.refresh_from_db()
    assert confirmation.status == ContactConfirmation.Status.CONFIRMED
    # the link is single-use
    assert b"no longer active" in client.get(url).content


def test_public_confirmation_page_update(client, active_plan, contacts):
    confirmation = services.request_confirmation(contacts["ema"])
    url = reverse("confirm:contact", args=[confirmation.token])
    client.post(url, {"phone_primary": "(608) 555-0111", "phone_secondary": "(608) 555-0112", "note": "New cell"})
    contacts["ema"].refresh_from_db()
    assert contacts["ema"].phone_primary == "(608) 555-0111"
    confirmation.refresh_from_db()
    assert confirmation.submitted_note == "New cell"


def test_unknown_token_is_404(client, db):
    assert client.get("/confirm/00000000-0000-0000-0000-000000000000/").status_code == 404


def test_overview_and_owner_actions(client_owner, active_plan, contacts):
    url = reverse("upkeep:overview", args=[active_plan.pk])
    assert client_owner.get(url).status_code == 200
    client_owner.post(reverse("upkeep:contact_request", args=[active_plan.pk, contacts["owner"].pk]))
    assert ContactConfirmation.objects.filter(contact=contacts["owner"], status="pending").exists()
    client_owner.post(reverse("upkeep:contact_confirmed", args=[active_plan.pk, contacts["nws"].pk]))
    contacts["nws"].refresh_from_db()
    assert contacts["nws"].last_confirmed_at is not None
    client_owner.post(reverse("upkeep:request_all", args=[active_plan.pk]))
    assert ContactConfirmation.objects.filter(contact=contacts["ema"]).exists()


def test_schedule_and_log_exercise(client_owner, active_plan):
    today = timezone.localdate()
    client_owner.post(
        reverse("upkeep:exercise_schedule", args=[active_plan.pk]), {"kind": "tabletop", "scheduled_for": today}
    )
    exercise = Exercise.objects.get(plan=active_plan, kind="tabletop")
    log_url = reverse("upkeep:exercise_log", args=[active_plan.pk, exercise.pk])
    assert client_owner.get(log_url).status_code == 200
    response = client_owner.post(
        log_url,
        {"kind": "tabletop", "conducted_on": today, "participants": "Owner\nEMA", "findings": "Went well"},
    )
    assert response.status_code == 302
    exercise.refresh_from_db()
    assert exercise.status == "completed"
    # logging schedules the next tabletop Wisconsin requires, five years on
    following = Exercise.objects.get(plan=active_plan, status="scheduled", kind="tabletop")
    assert following.scheduled_for.year == today.year + 5


def test_cancel_exercise(client_owner, active_plan):
    exercise = Exercise.objects.create(plan=active_plan, kind="drill", scheduled_for=timezone.localdate())
    client_owner.post(reverse("upkeep:exercise_log", args=[active_plan.pk, exercise.pk]), {"cancel": "1"})
    exercise.refresh_from_db()
    assert exercise.status == "cancelled"


def test_record_annual_review(client_owner, active_plan):
    client_owner.post(
        reverse("upkeep:review_new", args=[active_plan.pk]),
        {"reviewed_on": timezone.localdate(), "reviewed_by": "Harold", "contacts_verified": "on"},
    )
    assert active_plan.annual_reviews.get().contacts_verified


def test_upkeep_command(active_plan):
    out = io.StringIO()
    call_command("damready_upkeep", stdout=out)
    assert "confirmation emails sent" in out.getvalue()
    out = io.StringIO()
    call_command("damready_upkeep", "--dry-run", stdout=out)
    assert "due for confirmation" in out.getvalue()
