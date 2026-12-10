from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from damready.core.access import get_dam_for_user, primary_organization, require_member, user_organizations
from damready.dams import nid
from damready.dams.forms import DamForm
from damready.dams.models import Dam, NIDDam
from damready.plans.models import EmergencyActionPlan
from damready.plans.state_template import template_for_state


def _start_plan(dam: Dam) -> EmergencyActionPlan:
    return EmergencyActionPlan.objects.create(dam=dam, template_code=template_for_state(dam.state).code)


def _organization_for(request):
    organization = primary_organization(request.user)
    if organization is None:
        raise Http404("You are not a member of any organization.")
    require_member(request.user, organization, edit=True)
    return organization


@login_required
def dam_new(request):
    organization = _organization_for(request)
    return render(
        request,
        "dams/new.html",
        {"organization": organization, "nid_count": NIDDam.objects.count(), "state": organization.state},
    )


@login_required
@require_POST
def dam_claim(request):
    """Create the owner's dam (and a draft plan) from an NID record."""
    organization = _organization_for(request)
    record = get_object_or_404(NIDDam, nid_id=request.POST.get("nid_id", "").upper())
    existing = Dam.objects.filter(organization=organization, nid_id=record.nid_id).first()
    if existing:
        messages.info(request, f"{existing} is already in your account.")
        plan = existing.plans.first() or _start_plan(existing)
        return redirect(plan)
    with transaction.atomic():
        dam = Dam.from_nid(record, organization)
        dam.save()
        plan = _start_plan(dam)
    messages.success(
        request,
        f"Filled in {dam.name} from the National Inventory of Dams. Check the details, "
        "then add directions and a description for responders.",
    )
    return redirect(plan)


@login_required
def dam_manual(request):
    organization = _organization_for(request)
    form = DamForm(request.POST or None, initial={"state": organization.state})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            dam = form.save(commit=False)
            dam.organization = organization
            dam.save()
            plan = _start_plan(dam)
        messages.success(request, f"Added {dam.name}.")
        return redirect(plan)
    return render(request, "dams/form.html", {"form": form, "title": "Enter a dam by hand"})


@login_required
def dam_detail(request, pk: int):
    dam = get_dam_for_user(request.user, pk)
    return render(request, "dams/detail.html", {"dam": dam, "plans": dam.plans.all()})


@login_required
def dam_edit(request, pk: int):
    dam = get_dam_for_user(request.user, pk, edit=True)
    form = DamForm(request.POST or None, instance=dam)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Dam details saved.")
        return redirect(dam)
    return render(request, "dams/form.html", {"form": form, "dam": dam, "title": f"Edit {dam.name}"})


@login_required
@require_POST
def dam_refresh_from_nid(request, pk: int):
    dam = get_dam_for_user(request.user, pk, edit=True)
    record = NIDDam.objects.filter(nid_id=dam.nid_id).first() if dam.nid_id else None
    if record is None:
        messages.error(request, "This dam has no matching record in the loaded National Inventory of Dams.")
    else:
        directions, description, operator = dam.directions, dam.description, dam.operator_name
        dam.apply_nid(record)
        dam.directions, dam.description, dam.operator_name = directions, description, operator
        dam.save()
        messages.success(request, "Updated inventory values from the National Inventory of Dams.")
    return redirect(dam)


@login_required
@require_GET
def nid_search(request):
    if not user_organizations(request.user).exists():
        raise Http404
    results = nid.search(request.GET.get("q", ""), state=request.GET.get("state", ""), limit=25)
    return JsonResponse({"results": [r.as_search_result() for r in results]})
