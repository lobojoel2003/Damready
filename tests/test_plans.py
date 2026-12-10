import io

import pytest
from django.core.management import call_command
from django.urls import reverse

from damready.core.models import Organization
from damready.plans import calltree
from damready.plans.models import Contact, EmergencyActionPlan, PlanRevision
from damready.plans.readiness import plan_checks, readiness_score
from damready.upkeep.models import Exercise


def test_readiness_for_new_plan(plan):
    checks = {c.key: c for c in plan_checks(plan)}
    assert checks["dam"].ok
    assert not checks["contacts"].ok
    assert not checks["flowcharts"].ok
    assert not checks["map"].ok
    assert not checks["published"].ok
    assert 0 < readiness_score(list(checks.values())) < 50


def test_readiness_counts_contacts_and_flowcharts(plan, contacts, flood_map):
    for level in plan.template.level_codes:
        calltree.seed_from_template(plan, level)
    checks = {c.key: c for c in plan_checks(plan)}
    assert checks["contacts"].ok
    assert checks["flowcharts"].ok
    assert checks["map"].ok
    assert not checks["confirmed"].ok
    assert "need confirming" in checks["confirmed"].detail


def test_plan_detail_page(client_owner, plan):
    response = client_owner.get(reverse("plans:detail", args=[plan.pk]))
    assert response.status_code == 200
    assert b"Readiness" in response.content
    assert b"Official template" in response.content  # unverified state template warning


def test_settings_change_template(client_owner, plan):
    response = client_owner.post(
        reverse("plans:settings", args=[plan.pk]), {"template_code": "FEMA", "prepared_by": "Me", "status": "draft"}
    )
    assert response.status_code == 302
    plan.refresh_from_db()
    assert plan.template_code == "FEMA"


def test_text_form_keeps_defaults_unless_changed(client_owner, plan):
    url = reverse("plans:text", args=[plan.pk])
    page = client_owner.get(url)
    assert page.status_code == 200
    form = page.context["form"]
    data = {name: field.initial for name, field in form.fields.items()}
    client_owner.post(url, data)
    plan.refresh_from_db()
    assert plan.section_text == {} and plan.level_actions == {} and plan.termination_text == ""
    data["section_purpose"] = "Custom purpose."
    data["actions_L1"] = "Look.\nCall."
    data["termination"] = "Custom end."
    client_owner.post(url, data)
    plan.refresh_from_db()
    assert plan.text_for("purpose") == "Custom purpose."
    assert plan.actions_for("L1") == ["Look.", "Call."]
    assert plan.termination() == "Custom end."
    data["section_purpose"] = ""
    client_owner.post(url, data)
    plan.refresh_from_db()
    assert "Willow Creek Dam" in plan.text_for("purpose")  # back to the template default


def test_contacts_add_edit_and_remove(client_owner, plan):
    url = reverse("plans:contacts", args=[plan.pk])
    client_owner.post(
        url,
        {"category": "local_ema", "name": "County EM", "phone_primary": "(608) 555-0128", "confirmed_now": "on"},
    )
    contact = Contact.objects.get(name="County EM")
    assert contact.organization == plan.organization
    assert contact.last_confirmed_at is not None
    assert b"County EM" in client_owner.get(url).content
    calltree.save_tree(plan, "L1", [{"contact": contact.pk}])
    edit = reverse("plans:contact_edit", args=[plan.pk, contact.pk])
    client_owner.post(edit, {"category": "local_ema", "name": "County EM Director", "phone_primary": "911"})
    contact.refresh_from_db()
    assert contact.name == "County EM Director"
    client_owner.post(edit, {"deactivate": "1"})
    contact.refresh_from_db()
    assert not contact.is_active
    assert not plan.call_nodes.exists()


def test_cannot_edit_other_organizations_contact(client_owner, plan):
    stranger = Contact.objects.create(
        organization=Organization.objects.create(name="Other"), name="Stranger", phone_primary="1"
    )
    assert client_owner.get(reverse("plans:contact_edit", args=[plan.pk, stranger.pk])).status_code == 404


def test_holders(client_owner, plan):
    url = reverse("plans:holders", args=[plan.pk])
    client_owner.post(url, {"name": "County EM", "copies": 2})
    holder = plan.holders.get()
    assert holder.copies == 2
    client_owner.post(url, {"delete": holder.pk})
    assert not plan.holders.exists()


def test_publish_creates_revision_with_pdf_and_schedules_drills(client_owner, plan, contacts):
    calltree.seed_from_template(plan, "L3")
    url = reverse("plans:publish", args=[plan.pk])
    assert client_owner.get(url).status_code == 200
    response = client_owner.post(url, {"summary": "First plan."})
    assert response.status_code == 302
    plan.refresh_from_db()
    assert plan.version == 1 and plan.status == "active" and plan.effective_date
    revision = PlanRevision.objects.get(plan=plan)
    assert revision.pdf.read(4) == b"%PDF"
    assert Exercise.objects.filter(plan=plan, auto_scheduled=True).count() == 2
    client_owner.post(url, {"summary": "Second."})
    plan.refresh_from_db()
    assert plan.version == 2
    pdf_response = client_owner.get(reverse("documents:revision_pdf", args=[plan.pk, 1]))
    assert pdf_response.status_code == 200
    assert b"".join(pdf_response.streaming_content).startswith(b"%PDF")


def test_viewer_cannot_publish(client, viewer, plan):
    client.force_login(viewer)
    assert client.post(reverse("plans:publish", args=[plan.pk]), {"summary": "x"}).status_code == 404
    plan.refresh_from_db()
    assert plan.version == 0


@pytest.mark.django_db
def test_seed_demo_is_complete_and_idempotent():
    out = io.StringIO()
    call_command("seed_demo", stdout=out)
    assert "Demo loaded" in out.getvalue()
    plan = EmergencyActionPlan.objects.get(dam__name="Willow Creek Dam")
    checks = {c.key: c for c in plan_checks(plan)}
    for key in ("dam", "contacts", "flowcharts", "map", "at_risk", "published", "drill", "review"):
        assert checks[key].ok, key
    assert plan.dam.downstream_county_label() == "Juniper, WI; Kettle, WI"
    call_command("seed_demo", stdout=io.StringIO())
    assert EmergencyActionPlan.objects.filter(dam__name="Willow Creek Dam").count() == 1
    call_command("seed_demo", "--reset", stdout=io.StringIO())
    assert EmergencyActionPlan.objects.filter(dam__name="Willow Creek Dam").count() == 1
