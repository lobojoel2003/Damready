"""Render the full Emergency Action Plan and the one-page field card as PDF."""

from __future__ import annotations

import base64
import re
from datetime import timedelta

from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from damready.documents.flowchart import flatten_call_order, flowchart_svg
from damready.documents.staticmap import render_plan_map
from damready.plans.models import EmergencyActionPlan
from damready.version import get_build_info


def _data_uri(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def plan_context(plan: EmergencyActionPlan, *, include_maps: bool = True) -> dict:
    template = plan.template
    dam = plan.dam
    features = list(plan.at_risk_features.select_related("contact"))
    maps = list(plan.inundation_maps.all())
    levels = []
    for level in template.levels:
        svg = flowchart_svg(plan, level.code)
        width_px = int(re.search(r'width="(\d+)"', svg).group(1))
        levels.append(
            {
                "level": level,
                "svg": svg,
                "svg_b64": base64.b64encode(svg.encode("utf-8")).decode("ascii"),
                # print at about 1.15x the SVG's natural size, never wider than the page
                "width_in": round(width_px / 96 * 1.15, 2),
                "actions": plan.actions_for(level.code),
                "has_tree": plan.call_nodes.filter(level=level.code).exists(),
            }
        )
    contacts = list(plan.contacts_in_plan())
    for feature in features:
        if feature.contact and feature.contact not in contacts:
            contacts.append(feature.contact)
    year_ago = timezone.now() - timedelta(days=365)
    confirmations = []
    for contact in contacts:
        latest = contact.confirmations.exclude(responded_at=None).first()
        confirmations.append({"contact": contact, "latest": latest})
    texts = {section.id: plan.text_for(section.id) for section in template.text_sections}
    map_image = _data_uri(render_plan_map(plan, features=features)) if include_maps and maps else None
    return {
        "plan": plan,
        "dam": dam,
        "template": template,
        "sections": template.sections,
        "flowchart_section": next((s for s in template.sections if s.block == "flowcharts"), None),
        "levels": levels,
        "condition_rows": template.condition_rows(),
        "responsibilities": template.responsibilities,
        "contacts": contacts,
        "confirmations": confirmations,
        "features": features,
        "maps": maps,
        "map_image": map_image,
        "holders": plan.holders.all(),
        "exercises": plan.exercises.exclude(status="cancelled").order_by("-scheduled_for"),
        "reviews": plan.annual_reviews.all(),
        "revisions": plan.revisions.all(),
        "texts": texts,
        "termination": plan.termination(),
        "year_ago": year_ago,
        "generated_at": timezone.localtime(),
        "build_info": get_build_info(),
        "site_url": settings.DAMREADY_SITE_URL,
    }


def field_card_context(plan: EmergencyActionPlan) -> dict:
    template = plan.template
    features = list(plan.at_risk_features.select_related("contact"))
    numbered = list(enumerate(features, start=1))
    first_hit = sorted(
        numbered, key=lambda pair: (pair[1].arrival_minutes is None, pair[1].arrival_minutes or 0, pair[0])
    )[:7]
    columns = []
    rows = template.condition_rows()
    for index, level in enumerate(template.levels):
        signs = [f"{row['event']}: {row['cells'][index]}" for row in rows if row["cells"][index]]
        signs = sorted(signs, key=len)
        columns.append(
            {
                "level": level,
                "calls": flatten_call_order(plan, level.code),
                "signs": signs[:3],
                "actions": plan.actions_for(level.code)[:4],
            }
        )
    maps = plan.inundation_maps.exists()
    return {
        "plan": plan,
        "dam": plan.dam,
        "template": template,
        "columns": columns,
        "first_hit": first_hit,
        "map_image": _data_uri(render_plan_map(plan, 300, 230, features=features)) if maps else None,
        "generated_at": timezone.localtime(),
        "build_info": get_build_info(),
    }


def _write_pdf(html: str) -> bytes:
    from weasyprint import HTML

    return HTML(string=html, base_url=str(settings.PACKAGE_DIR)).write_pdf()


def render_plan_html(plan: EmergencyActionPlan) -> str:
    return render_to_string("documents/plan.html", plan_context(plan))


def render_plan_pdf(plan: EmergencyActionPlan) -> bytes:
    return _write_pdf(render_plan_html(plan))


def render_field_card_html(plan: EmergencyActionPlan) -> str:
    return render_to_string("documents/field_card.html", field_card_context(plan))


def render_field_card_pdf(plan: EmergencyActionPlan) -> bytes:
    return _write_pdf(render_field_card_html(plan))


def field_card_page_count(plan: EmergencyActionPlan) -> int:
    from weasyprint import HTML

    return len(HTML(string=render_field_card_html(plan), base_url=str(settings.PACKAGE_DIR)).render().pages)
