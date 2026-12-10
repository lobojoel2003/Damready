from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from damready.core.access import user_organizations
from damready.core.forms import SignupForm
from damready.core.models import Membership, Organization
from damready.plans.models import EmergencyActionPlan
from damready.plans.readiness import plan_checks, readiness_score
from damready.version import get_build_info


def home(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    return render(request, "core/home.html")


@login_required
def dashboard(request):
    organizations = list(user_organizations(request.user))
    plans = (
        EmergencyActionPlan.objects.filter(dam__organization__in=organizations)
        .exclude(status=EmergencyActionPlan.Status.ARCHIVED)
        .select_related("dam", "dam__organization")
        .order_by("dam__name")
    )
    rows = []
    for plan in plans:
        checks = plan_checks(plan)
        rows.append(
            {
                "plan": plan,
                "checks": checks,
                "score": readiness_score(checks),
                "todo": [c for c in checks if not c.ok],
            }
        )
    return render(request, "core/dashboard.html", {"rows": rows, "organizations": organizations})


def signup(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save(commit=False)
            user.email = form.cleaned_data["email"]
            user.save()
            organization = Organization.objects.create(
                name=form.cleaned_data["organization_name"],
                kind=form.cleaned_data["organization_kind"],
                state=form.cleaned_data["state"],
                email=user.email,
            )
            Membership.objects.create(user=user, organization=organization, role=Membership.Role.ADMIN)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.success(request, f"Welcome to Damready. Start by finding {organization}'s dam.")
        return redirect("dams:new")
    return render(request, "registration/signup.html", {"form": form})


@require_GET
@never_cache
def healthz(request):
    """Liveness and version probe for load balancers and deploy checks."""
    status, database = 200, "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        status, database = 503, "unavailable"
    payload = {"status": "ok" if status == 200 else "degraded", "database": database, **get_build_info().as_dict()}
    return JsonResponse(payload, status=status)
