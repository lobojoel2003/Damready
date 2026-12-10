from __future__ import annotations

from django.contrib.gis.db import models


def map_upload_to(instance: InundationMap, filename: str) -> str:
    return f"plans/{instance.plan_id}/inundation/{filename}"


class InundationMap(models.Model):
    """The area that would flood if the dam failed, for one scenario."""

    class Source(models.TextChoices):
        DSSWISE = "dsswise", "DSS-WISE Lite"
        HECRAS = "hecras", "HEC-RAS study"
        STATE = "state", "State dam safety program"
        ENGINEER = "engineer", "Engineer's study"
        OTHER = "other", "Other"

    class Scenario(models.TextChoices):
        SUNNY_DAY = "sunny_day", "Fair-weather (sunny day) failure"
        FLOOD = "flood", "Failure during a flood"
        NON_FAILURE = "non_failure", "Flood without failure"
        OTHER = "other", "Other"

    plan = models.ForeignKey("plans.EmergencyActionPlan", on_delete=models.CASCADE, related_name="inundation_maps")
    name = models.CharField(max_length=200)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.DSSWISE)
    scenario = models.CharField(max_length=20, choices=Scenario.choices, default=Scenario.SUNNY_DAY)
    boundary = models.MultiPolygonField(srid=4326)
    source_file = models.FileField(upload_to=map_upload_to, blank=True)
    prepared_by = models.CharField(max_length=200, blank=True)
    prepared_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["plan", "created_at"]

    def __str__(self) -> str:
        return self.name

    @property
    def area_sq_mi(self) -> float:
        projected = self.boundary.transform(5070, clone=True)  # CONUS Albers equal-area, metres
        return projected.area / 2_589_988.11

    @property
    def reach_miles(self) -> float:
        """Distance from the dam to the farthest point of the flood area."""
        dam = self.plan.dam.location.transform(5070, clone=True)
        hull = self.boundary.transform(5070, clone=True).convex_hull
        # The farthest point of any shape from a point is a vertex of its convex hull.
        if hull.geom_type == "Polygon":
            coords = hull.coords[0]
        elif hull.geom_type == "LineString":
            coords = hull.coords
        else:
            coords = [hull.coords]
        far = max((((x - dam.x) ** 2 + (y - dam.y) ** 2) ** 0.5 for x, y in coords), default=0.0)
        return far / 1609.344


class AtRiskFeature(models.Model):
    """A home, road or facility in the flood path that must be warned or closed."""

    class Kind(models.TextChoices):
        HOME = "home", "Home"
        BUSINESS = "business", "Business or farm building"
        ROAD = "road", "Road"
        BRIDGE = "bridge", "Bridge or crossing"
        CAMPGROUND = "campground", "Campground or park"
        SCHOOL = "school", "School or childcare"
        CRITICAL = "critical", "Critical facility (hospital, utility, care home)"
        OTHER = "other", "Other"

    plan = models.ForeignKey("plans.EmergencyActionPlan", on_delete=models.CASCADE, related_name="at_risk_features")
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.HOME)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    geom = models.GeometryField(srid=4326)
    occupants = models.PositiveIntegerField(null=True, blank=True, help_text="Typical number of people.")
    contact = models.ForeignKey(
        "plans.Contact",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="at_risk_features",
        help_text="Who to call to warn the people here.",
    )
    arrival_minutes = models.PositiveIntegerField("Flood arrival (minutes after breach)", null=True, blank=True)
    max_depth_ft = models.FloatField("Maximum flood depth (ft)", null=True, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["plan", "arrival_minutes", "position", "pk"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_line(self) -> bool:
        return self.geom.geom_type in {"LineString", "MultiLineString"}

    def as_geojson_feature(self, number: int | None = None) -> dict:
        import json

        return {
            "type": "Feature",
            "id": self.pk,
            "geometry": json.loads(self.geom.geojson),
            "properties": {
                "id": self.pk,
                "number": number,
                "kind": self.kind,
                "kind_label": self.get_kind_display(),
                "name": self.name,
                "address": self.address,
                "occupants": self.occupants,
                "arrival_minutes": self.arrival_minutes,
                "max_depth_ft": self.max_depth_ft,
                "contact": self.contact_id,
                "notes": self.notes,
            },
        }
