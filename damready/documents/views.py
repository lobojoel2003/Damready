from __future__ import annotations

import re

from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from damready.core.access import get_plan_for_user
from damready.documents import pdf
from damready.plans.models import PlanRevision


def _filename(plan, suffix: str) -> str:
    base = re.sub(r"[^A-Za-z0-9]+", "-", plan.dam.name).strip("-") or "dam"
    return f"{base}-{suffix}-{timezone.localdate():%Y%m%d}.pdf"


def _pdf_response(content: bytes, filename: str, request) -> HttpResponse:
    response = HttpResponse(content, content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def plan_pdf(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    if request.GET.get("html"):
        return HttpResponse(pdf.render_plan_html(plan))
    return _pdf_response(pdf.render_plan_pdf(plan), _filename(plan, "EAP"), request)


@login_required
def field_card_pdf(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    if request.GET.get("html"):
        return HttpResponse(pdf.render_field_card_html(plan))
    return _pdf_response(pdf.render_field_card_pdf(plan), _filename(plan, "field-card"), request)


@login_required
def revision_pdf(request, pk: int, version: int):
    plan = get_plan_for_user(request.user, pk)
    revision = get_object_or_404(PlanRevision, plan=plan, version=version)
    if not revision.pdf:
        raise Http404("No PDF was stored for this revision.")
    return FileResponse(
        revision.pdf.open("rb"), content_type="application/pdf", filename=_filename(plan, f"EAP-rev{version}")
    )
