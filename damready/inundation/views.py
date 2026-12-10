from __future__ import annotations

import json
import tempfile
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.gis.gdal import GDALException
from django.contrib.gis.geos import GEOSException, GEOSGeometry
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from damready.core.access import get_plan_for_user, membership_for
from damready.inundation.forms import FeatureForm, InundationUploadForm
from damready.inundation.importer import FloodMapError, read_flood_boundary
from damready.inundation.models import AtRiskFeature, InundationMap
from damready.inundation.services import update_downstream_counties

ALLOWED_FEATURE_GEOMETRIES = {"Point", "LineString"}


def plan_geojson(plan) -> dict:
    dam = plan.dam
    return {
        "dam": {"name": dam.name, "lon": dam.longitude, "lat": dam.latitude},
        "inundation": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": m.pk,
                    "geometry": json.loads(m.boundary.geojson),
                    "properties": {"id": m.pk, "name": m.name, "scenario": m.get_scenario_display()},
                }
                for m in plan.inundation_maps.all()
            ],
        },
        "features": features_collection(plan),
    }


def features_collection(plan) -> dict:
    features = list(plan.at_risk_features.select_related("contact"))
    return {
        "type": "FeatureCollection",
        "features": [f.as_geojson_feature(number=i) for i, f in enumerate(features, start=1)],
    }


@login_required
def editor(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    membership = membership_for(request.user, plan.organization)
    can_edit = bool(membership and membership.can_edit)
    maps = list(plan.inundation_maps.all())
    return render(
        request,
        "inundation/editor.html",
        {
            "plan": plan,
            "dam": plan.dam,
            "maps": maps,
            "form": InundationUploadForm(initial={"name": "Dam failure flood area"}) if can_edit else None,
            "can_edit": can_edit,
            "geojson": plan_geojson(plan),
            "kinds": AtRiskFeature.Kind.choices,
            "contacts": plan.organization.contacts.filter(is_active=True).order_by("name"),
            "features": plan.at_risk_features.select_related("contact"),
        },
    )


@login_required
@require_POST
def upload(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    form = InundationUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("inundation:editor", pk=plan.pk)
    upload_file = form.cleaned_data["upload"]
    suffix = Path(upload_file.name).suffix.lower()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"upload{suffix}"
        with path.open("wb") as handle:
            for chunk in upload_file.chunks():
                handle.write(chunk)
        try:
            imported = read_flood_boundary(path)
        except FloodMapError as exc:
            messages.error(request, f"Could not read the flood map: {exc}")
            return redirect("inundation:editor", pk=plan.pk)
    flood_map = form.save(commit=False)
    flood_map.plan = plan
    flood_map.boundary = imported.boundary
    upload_file.seek(0)
    flood_map.source_file.save(Path(upload_file.name).name, upload_file, save=False)
    flood_map.save()
    counties = update_downstream_counties(plan.dam)
    note = f" Counties in the flood path: {', '.join(str(c) for c in counties)}." if counties else ""
    messages.success(
        request,
        f"Imported {flood_map.name} ({imported.feature_count} polygon(s) from {imported.layer}), "
        f"{flood_map.area_sq_mi:.2f} sq mi.{note} Now mark the homes and roads at risk.",
    )
    return redirect("inundation:editor", pk=plan.pk)


@login_required
@require_POST
def delete_map(request, pk: int, map_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=True)
    flood_map = get_object_or_404(InundationMap, pk=map_pk, plan=plan)
    flood_map.source_file.delete(save=False)
    flood_map.delete()
    messages.success(request, "Removed the flood map.")
    return redirect("inundation:editor", pk=plan.pk)


def _feature_from_payload(plan, payload: dict, instance: AtRiskFeature | None = None):
    properties = payload.get("properties", payload)
    form = FeatureForm(properties, instance=instance)
    if not form.is_valid():
        return None, {"error": "; ".join(f"{k}: {', '.join(v)}" for k, v in form.errors.items())}
    feature = form.save(commit=False)
    feature.plan = plan
    contact_id = properties.get("contact")
    feature.contact = (
        plan.organization.contacts.filter(pk=contact_id).first() if str(contact_id or "").isdigit() else None
    )
    geometry = payload.get("geometry")
    if geometry is not None or instance is None:
        try:
            geom = GEOSGeometry(json.dumps(geometry), srid=4326)
        except (GEOSException, GDALException, ValueError, TypeError):
            return None, {"error": "Invalid geometry."}
        if geom.geom_type not in ALLOWED_FEATURE_GEOMETRIES or geom.empty:
            return None, {"error": "Mark a point (home, building) or a line (road)."}
        feature.geom = geom
    feature.save()
    return feature, None


@login_required
@require_http_methods(["GET", "POST"])
def features_api(request, pk: int):
    plan = get_plan_for_user(request.user, pk, edit=request.method == "POST")
    if request.method == "POST":
        try:
            payload = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON."}, status=400)
        feature, error = _feature_from_payload(plan, payload)
        if error:
            return JsonResponse(error, status=400)
        return JsonResponse(feature.as_geojson_feature(), status=201)
    return JsonResponse(features_collection(plan))


@login_required
@require_http_methods(["GET", "POST", "PATCH", "DELETE"])
def feature_api(request, pk: int, feature_pk: int):
    plan = get_plan_for_user(request.user, pk, edit=request.method != "GET")
    feature = get_object_or_404(AtRiskFeature, pk=feature_pk, plan=plan)
    if request.method == "DELETE":
        feature.delete()
        return JsonResponse({"deleted": feature_pk})
    if request.method in {"POST", "PATCH"}:
        try:
            payload = json.loads(request.body or b"{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON."}, status=400)
        merged = {**feature.as_geojson_feature()["properties"], **payload.get("properties", {})}
        feature, error = _feature_from_payload(
            plan, {"properties": merged, "geometry": payload.get("geometry")}, instance=feature
        )
        if error:
            return JsonResponse(error, status=400)
    return JsonResponse(feature.as_geojson_feature())


@login_required
def plan_geojson_view(request, pk: int):
    plan = get_plan_for_user(request.user, pk)
    return JsonResponse(plan_geojson(plan))
