from __future__ import annotations

from django.contrib.gis.db.models import Union

from damready.dams.models import County, Dam
from damready.inundation.models import InundationMap


def flood_union(plan):
    """All of a plan's flood boundaries merged into one geometry (or None)."""
    return InundationMap.objects.filter(plan=plan).aggregate(u=Union("boundary"))["u"]


def update_downstream_counties(dam: Dam) -> list[County]:
    """Name the counties in the flood path, from loaded county boundaries.

    The dam's own county is always included. When no county boundaries are
    loaded, the dam keeps its NID county as the downstream county.
    """
    union = InundationMap.objects.filter(plan__dam=dam).aggregate(u=Union("boundary"))["u"]
    area = union.union(dam.location) if union else dam.location
    counties = list(County.objects.filter(geom__intersects=area).order_by("state", "name"))
    if counties:
        dam.downstream_counties.set(counties)
        dam.downstream_county_names = "; ".join(f"{c.name}, {c.state}" for c in counties)[:500]
        dam.save(update_fields=["downstream_county_names", "updated_at"])
    return counties
