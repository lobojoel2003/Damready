from __future__ import annotations

from django.contrib.gis.db import models
from django.contrib.gis.geos import Point
from django.urls import reverse


class HazardClass(models.TextChoices):
    HIGH = "high", "High"
    SIGNIFICANT = "significant", "Significant"
    LOW = "low", "Low"
    UNDETERMINED = "undetermined", "Undetermined"


def normalize_hazard(value: str | None) -> str:
    """Map NID hazard text ('High', 'Significant'...) or legacy codes ('H', 'S', 'L') to a class."""
    text = (value or "").strip().lower()
    legacy = {"h": HazardClass.HIGH, "s": HazardClass.SIGNIFICANT, "l": HazardClass.LOW}
    if text in legacy:
        return legacy[text]
    for choice in (HazardClass.HIGH, HazardClass.SIGNIFICANT, HazardClass.LOW):
        if text.startswith(choice.value):
            return choice.value
    return HazardClass.UNDETERMINED


class NIDDam(models.Model):
    """A read-only row from the USACE National Inventory of Dams (NID).

    Refreshed by ``manage.py import_nid``. Owners never edit these rows: when
    they pick a dam, the values are copied into their own :class:`Dam`.
    """

    nid_id = models.CharField("NID ID", max_length=12, unique=True)
    name = models.CharField(max_length=255, blank=True)
    other_names = models.CharField(max_length=500, blank=True)
    owner_names = models.CharField(max_length=500, blank=True)
    owner_type = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=2, db_index=True)
    county = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    distance_to_city_mi = models.FloatField(null=True, blank=True)
    river = models.CharField(max_length=255, blank=True)
    location = models.PointField(srid=4326, null=True, blank=True)
    dam_type = models.CharField(max_length=100, blank=True)
    purposes = models.CharField(max_length=255, blank=True)
    height_ft = models.FloatField(null=True, blank=True)
    length_ft = models.FloatField(null=True, blank=True)
    nid_storage_acft = models.FloatField(null=True, blank=True)
    max_storage_acft = models.FloatField(null=True, blank=True)
    normal_storage_acft = models.FloatField(null=True, blank=True)
    surface_area_acres = models.FloatField(null=True, blank=True)
    drainage_area_sqmi = models.FloatField(null=True, blank=True)
    max_discharge_cfs = models.FloatField(null=True, blank=True)
    year_completed = models.PositiveIntegerField(null=True, blank=True)
    hazard_potential = models.CharField(max_length=20, choices=HazardClass.choices, default=HazardClass.UNDETERMINED)
    condition_assessment = models.CharField(max_length=50, blank=True)
    eap_prepared = models.CharField(max_length=30, blank=True)
    eap_last_revision = models.DateField(null=True, blank=True)
    last_inspection = models.DateField(null=True, blank=True)
    state_regulatory_agency = models.CharField(max_length=255, blank=True)
    spillway_type = models.CharField(max_length=100, blank=True)
    raw = models.JSONField(default=dict, blank=True, help_text="Every column of the source row.")
    imported_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state", "name"]
        verbose_name = "NID dam"
        verbose_name_plural = "NID dams"
        indexes = [models.Index(fields=["name"])]

    def __str__(self) -> str:
        return f"{self.name or 'Unnamed dam'} ({self.nid_id})"

    def as_search_result(self) -> dict:
        return {
            "nid_id": self.nid_id,
            "name": self.name,
            "state": self.state,
            "county": self.county,
            "city": self.city,
            "river": self.river,
            "hazard": self.get_hazard_potential_display(),
            "hazard_code": self.hazard_potential,
            "height_ft": self.height_ft,
            "max_storage_acft": self.max_storage_acft,
            "eap_prepared": self.eap_prepared,
            "lat": self.location.y if self.location else None,
            "lon": self.location.x if self.location else None,
        }


class County(models.Model):
    """US county boundary (Census cartographic boundary file)."""

    geoid = models.CharField(max_length=5, unique=True)
    name = models.CharField(max_length=100)
    state = models.CharField(max_length=2, db_index=True)
    geom = models.MultiPolygonField(srid=4326)

    class Meta:
        ordering = ["state", "name"]
        verbose_name_plural = "counties"

    def __str__(self) -> str:
        return f"{self.name}, {self.state}"


class Dam(models.Model):
    """A dam an organization is responsible for, and the subject of a plan."""

    organization = models.ForeignKey("core.Organization", on_delete=models.CASCADE, related_name="dams")
    nid_record = models.ForeignKey(
        NIDDam, on_delete=models.SET_NULL, null=True, blank=True, related_name="claims", verbose_name="NID record"
    )
    nid_id = models.CharField("NID ID", max_length=12, blank=True)
    state_id = models.CharField("State dam ID", max_length=40, blank=True)
    name = models.CharField(max_length=255)
    other_names = models.CharField(max_length=500, blank=True)
    state = models.CharField(max_length=2)
    county = models.CharField(max_length=100, blank=True)
    nearest_city = models.CharField("Nearest downstream community", max_length=100, blank=True)
    distance_to_city_mi = models.FloatField("Distance to that community (mi)", null=True, blank=True)
    river = models.CharField("River or stream", max_length=255, blank=True)
    location = models.PointField(srid=4326)
    dam_type = models.CharField(max_length=100, blank=True)
    purposes = models.CharField(max_length=255, blank=True)
    height_ft = models.FloatField("Height (ft)", null=True, blank=True)
    length_ft = models.FloatField("Crest length (ft)", null=True, blank=True)
    max_storage_acft = models.FloatField("Maximum storage (acre-ft)", null=True, blank=True)
    normal_storage_acft = models.FloatField("Normal storage (acre-ft)", null=True, blank=True)
    surface_area_acres = models.FloatField("Normal surface area (acres)", null=True, blank=True)
    drainage_area_sqmi = models.FloatField("Drainage area (sq mi)", null=True, blank=True)
    spillway_type = models.CharField(max_length=100, blank=True)
    year_completed = models.PositiveIntegerField(null=True, blank=True)
    hazard_class = models.CharField(max_length=20, choices=HazardClass.choices, default=HazardClass.UNDETERMINED)
    owner_name = models.CharField(max_length=255, blank=True)
    owner_type = models.CharField(max_length=100, blank=True)
    operator_name = models.CharField(max_length=255, blank=True, help_text="Day-to-day operator or dam tender.")
    directions = models.TextField(
        "Directions to the dam",
        blank=True,
        help_text="How emergency responders reach the dam, including gates and keys.",
    )
    description = models.TextField(
        "Physical description",
        blank=True,
        help_text="Embankment, spillways, outlet works and anything a responder must know.",
    )
    downstream_counties = models.ManyToManyField(County, blank=True, related_name="+")
    downstream_county_names = models.CharField(
        max_length=500,
        blank=True,
        help_text="Counties in the flood path. Filled in from the inundation map when county boundaries are loaded.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("dams:detail", args=[self.pk])

    @property
    def latitude(self) -> float:
        return self.location.y

    @property
    def longitude(self) -> float:
        return self.location.x

    @property
    def is_high_hazard(self) -> bool:
        return self.hazard_class == HazardClass.HIGH

    @classmethod
    def from_nid(cls, nid: NIDDam, organization) -> Dam:
        dam = cls(organization=organization)
        dam.apply_nid(nid)
        return dam

    def apply_nid(self, nid: NIDDam) -> None:
        """Copy inventory values from an NID row into this dam."""
        self.nid_record = nid
        self.nid_id = nid.nid_id
        self.name = nid.name or self.name or nid.nid_id
        self.other_names = nid.other_names
        self.state = nid.state
        self.county = nid.county
        self.nearest_city = nid.city
        self.distance_to_city_mi = nid.distance_to_city_mi
        self.river = nid.river
        self.location = nid.location or self.location or Point(0, 0, srid=4326)
        self.dam_type = nid.dam_type
        self.purposes = nid.purposes
        self.height_ft = nid.height_ft
        self.length_ft = nid.length_ft
        self.max_storage_acft = nid.max_storage_acft
        self.normal_storage_acft = nid.normal_storage_acft
        self.surface_area_acres = nid.surface_area_acres
        self.drainage_area_sqmi = nid.drainage_area_sqmi
        self.spillway_type = nid.spillway_type
        self.year_completed = nid.year_completed
        self.hazard_class = nid.hazard_potential
        self.owner_name = nid.owner_names
        self.owner_type = nid.owner_type

    def downstream_county_label(self) -> str:
        if self.pk and self.downstream_counties.exists():
            return "; ".join(str(c) for c in self.downstream_counties.all())
        if self.downstream_county_names:
            return self.downstream_county_names
        return f"{self.county} County, {self.state}" if self.county else ""
