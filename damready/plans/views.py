from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from damready.core.access import get_plan_for_user, membership_for
from damready.plans import calltree
from damready.plans.forms import ContactForm, PlanHolderForm, PlanSettingsForm, PlanTextForm, PublishForm
from damready.plans.models import Contact, ContactCategory, EmergencyActionPlan, PlanHolder, PlanRevision
from damready.plans.readiness import plan_checks, readiness_score


def _can_edit(request, plan) -> bool:
    membership = membership_for(request.user, plan.organization)
    return bool(membership and membership.can_edit)


@login_required
def plan_detail(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    checks = plan_checks(plan)
    template = plan.template
    levels = [{"level": lv, "count": plan.call_nodes.filter(level=lv.code).count()} for lv in template.levels]
    return render(
        request,
        "plans/detail.html",
        {
            "plan": plan,
            "dam": plan.dam,
            "template": template,
            "checks": checks,
            "score": readiness_score(checks),
            "levels": levels,
            "can_edit": _can_edit(request, plan),
            "revisions": plan.revisions.all()[:5],
        },
    )


@login_required
def plan_settings(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    form = PlanSettingsForm(request.POST or None, instance=plan)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Plan settings saved.")
        return redirect(plan)
    return render(request, "plans/settings.html", {"plan": plan, "form": form, "template": plan.template})


@login_required
def plan_text(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    form = PlanTextForm(plan, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Plan text saved.")
        return redirect("plans:text", pk=plan.pk)
    return render(request, "plans/text.html", {"plan": plan, "form": form, "template": plan.template})


@login_required
def contacts(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    can_edit = _can_edit(request, plan)
    form = ContactForm(request.POST or None) if can_edit else None
    if request.method == "POST":
        if not can_edit:
            raise Http404
        if form.is_valid():
            contact = form.save(commit=False)
            contact.organization = plan.organization
            if form.cleaned_data["confirmed_now"]:
                contact.last_confirmed_at = timezone.now()
            contact.save()
            messages.success(request, f"Added {contact}.")
            return redirect("plans:contacts", pk=plan.pk)
    in_plan = set(plan.call_nodes.values_list("contact_id", flat=True))
    rows = [
        {"contact": c, "in_plan": c.pk in in_plan}
        for c in plan.organization.contacts.filter(is_active=True).order_by("category", "name")
    ]
    phones = {row["contact"].phone_primary for row in rows}
    agency_numbers = [dict(entry, added=entry["phone"] in phones) for entry in plan.template.agency_contacts]
    return render(
        request,
        "plans/contacts.html",
        {
            "plan": plan,
            "rows": rows,
            "form": form,
            "can_edit": can_edit,
            "categories": ContactCategory,
            "agency_numbers": agency_numbers,
            "agency_numbers_missing": any(not a["added"] for a in agency_numbers),
        },
    )


@login_required
@require_POST
def add_agency_contacts(request, pk: int):
    """Add the emergency numbers printed in the state's template to the contact directory."""
    plan = get_plan_for_user(request.user, pk, edit=True)
    existing = set(plan.organization.contacts.filter(is_active=True).values_list("phone_primary", flat=True))
    added = []
    for entry in plan.template.agency_contacts:
        if entry["phone"] in existing:
            continue
        added.append(
            Contact.objects.create(
                organization=plan.organization,
                category=entry.get("category", "other"),
                name=entry["name"],
                agency=entry.get("agency", ""),
                phone_primary=entry["phone"],
                phone_secondary=entry.get("phone_secondary", ""),
                notes=entry.get("notes", "")[:300],
                available_24h=bool(entry.get("available_24h")),
            )
        )
    if added:
        messages.success(
            request,
            f"Added {len(added)} number(s) from the {plan.template.name} template. "
            "Confirm them during your annual review, and drag them into your flowcharts.",
        )
    else:
        messages.info(request, "Those numbers are already in your contact directory.")
    return redirect("plans:contacts", pk=plan.pk)


@login_required
def contact_edit(request, pk: int, contact_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    contact = get_object_or_404(Contact, pk=contact_pk, organization=plan.organization)
    form = ContactForm(request.POST or None, instance=contact)
    if request.method == "POST":
        if "deactivate" in request.POST:
            contact.is_active = False
            contact.save(update_fields=["is_active", "updated_at"])
            contact.call_nodes.all().delete()
            messages.success(request, f"Removed {contact} from the directory and from every flowchart.")
            return redirect("plans:contacts", pk=plan.pk)
        if form.is_valid():
            contact = form.save(commit=False)
            if form.cleaned_data["confirmed_now"]:
                contact.last_confirmed_at = timezone.now()
            contact.save()
            messages.success(request, f"Saved {contact}.")
            return redirect("plans:contacts", pk=plan.pk)
    return render(request, "plans/contact_form.html", {"plan": plan, "contact": contact, "form": form})


@login_required
def calltree_builder(request, pk: int, level: str):
    plan = get_plan_for_user(request.user, pk)
    template = plan.template
    current = template.level(level)
    if current is None:
        raise Http404("Unknown emergency level")
    contacts_qs = plan.organization.contacts.filter(is_active=True).order_by("category", "name")
    return render(
        request,
        "plans/calltree.html",
        {
            "plan": plan,
            "template": template,
            "level": current,
            "can_edit": _can_edit(request, plan),
            "contacts_json": [calltree.contact_payload(c) for c in contacts_qs],
            "tree_json": calltree.serialize_tree(plan, level),
            "other_levels": [lv for lv in template.levels if lv.code != level],
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def calltree_api(request, pk: int, level: str):
    plan = get_plan_for_user(request.user, pk, edit=request.method == "POST")
    if plan.template.level(level) is None:
        raise Http404("Unknown emergency level")
    if request.method == "POST":
        try:
            payload = json.loads(request.body or b"{}")
            count = calltree.save_tree(plan, level, payload.get("tree", []))
        except (json.JSONDecodeError, AttributeError):
            return JsonResponse({"error": 'Send JSON like {"tree": [...]}.'}, status=400)
        except calltree.TreeError as exc:
            return JsonResponse({"error": str(exc)}, status=400)
        return JsonResponse({"saved": count, "tree": calltree.serialize_tree(plan, level)})
    return JsonResponse({"tree": calltree.serialize_tree(plan, level)})


@login_required
@require_POST
def calltree_seed(request, pk: int, level: str):
    plan = get_plan_for_user(request.user, pk, edit=True)
    if plan.template.level(level) is None:
        raise Http404("Unknown emergency level")
    source = request.POST.get("from_level")
    if source:
        if plan.template.level(source) is None:
            raise Http404("Unknown emergency level")
        count = calltree.save_tree(plan, level, calltree.serialize_tree(plan, source))
        messages.success(request, f"Copied {count} boxes from {plan.template.level(source).short}.")
    else:
        count = calltree.seed_from_template(plan, level)
        if count:
            messages.success(request, f"Started the flowchart with {count} contacts from the template.")
        else:
            messages.warning(request, "Add contacts first: the template places them by their role.")
    return redirect("plans:calltree", pk=plan.pk, level=level)


@login_required
def calltree_svg(request, pk: int, level: str):
    from damready.documents.flowchart import flowchart_svg

    plan = get_plan_for_user(request.user, pk)
    if plan.template.level(level) is None:
        raise Http404("Unknown emergency level")
    return HttpResponse(flowchart_svg(plan, level), content_type="image/svg+xml")


@login_required
def holders(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    can_edit = _can_edit(request, plan)
    form = PlanHolderForm(request.POST or None) if can_edit else None
    if request.method == "POST":
        if not can_edit:
            raise Http404
        if "delete" in request.POST:
            PlanHolder.objects.filter(plan=plan, pk=request.POST.get("delete")).delete()
            messages.success(request, "Removed the plan holder.")
            return redirect("plans:holders", pk=plan.pk)
        if form.is_valid():
            holder = form.save(commit=False)
            holder.plan = plan
            holder.revision_held = plan.version or None
            holder.save()
            messages.success(request, f"Added {holder}.")
            return redirect("plans:holders", pk=plan.pk)
    return render(request, "plans/holders.html", {"plan": plan, "form": form, "can_edit": can_edit})


@login_required
def publish(request, pk: int):
    from damready.documents.pdf import render_plan_pdf
    from damready.upkeep.services import schedule_exercises

    plan = get_plan_for_user(request.user, pk)
    can_edit = _can_edit(request, plan)
    form = PublishForm(request.POST or None) if can_edit else None
    if request.method == "POST":
        if not can_edit:
            raise Http404
        if form.is_valid():
            with transaction.atomic():
                plan = EmergencyActionPlan.objects.select_for_update().get(pk=plan.pk)
                plan.version += 1
                plan.status = EmergencyActionPlan.Status.ACTIVE
                plan.effective_date = timezone.localdate()
                plan.save(update_fields=["version", "status", "effective_date", "updated_at"])
                revision = PlanRevision.objects.create(
                    plan=plan, version=plan.version, summary=form.cleaned_data["summary"], revised_by=request.user
                )
                pdf = render_plan_pdf(plan)
                revision.pdf.save(f"{plan.dam.name[:40]}-EAP.pdf".replace(" ", "-"), ContentFile(pdf), save=True)
                plan.holders.update(revision_held=None)
            scheduled = schedule_exercises(plan)
            note = f" Scheduled {len(scheduled)} exercise(s)." if scheduled else ""
            messages.success(
                request,
                f"Published revision {plan.version}. Send the new copy to every plan holder.{note}",
            )
            return redirect(plan)
    checks = plan_checks(plan)
    return render(
        request,
        "plans/publish.html",
        {
            "plan": plan,
            "form": form,
            "checks": [c for c in checks if c.group == "build"],
            "revisions": plan.revisions.all(),
            "can_edit": can_edit,
        },
    )
