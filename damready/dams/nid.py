"""Read National Inventory of Dams (NID) CSV exports.

The NID's CSV headers have changed over the years (``NIDID`` in the legacy
export, ``NID ID`` in the current one), so columns are matched on a
normalised name with a list of aliases instead of a fixed header. A title
line before the header row, as some exports include, is skipped.
"""

from __future__ import annotations

import csv
import io
import logging
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime

from django.contrib.gis.geos import Point
from django.db import transaction

from damready.dams.models import NIDDam, normalize_hazard

log = logging.getLogger(__name__)

STATE_NAMES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR", "guam": "GU", "american samoa": "AS", "virgin islands": "VI",
    "northern mariana islands": "MP",
}  # fmt: skip
STATE_CODES = set(STATE_NAMES.values())

# field name -> accepted (normalised) column names, most specific first.
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "nid_id": ("nidid", "nid"),
    "name": ("damname", "name"),
    "other_names": ("othernames", "othername"),
    "owner_names": ("ownernames", "ownername", "owner"),
    "owner_type": ("primaryownertype", "ownertypes", "ownertype"),
    "state": ("state", "statecode", "stateabbreviation"),
    "county": ("county", "countyname"),
    "city": ("city", "nearestcity"),
    "distance_to_city_mi": ("distancetonearestcitymiles", "distancetonearestcity", "distance"),
    "river": ("riverorstreamname", "riverorstream", "river"),
    "latitude": ("latitude", "lat"),
    "longitude": ("longitude", "lon", "long"),
    "dam_type": ("primarydamtype", "damtypes", "damtype"),
    "purposes": ("purposes", "primarypurpose", "purpose"),
    "height_ft": ("nidheightft", "nidheight", "damheightft", "damheight"),
    "length_ft": ("damlengthft", "damlength"),
    "nid_storage_acft": ("nidstorageacreft", "nidstorage"),
    "max_storage_acft": ("maxstorageacreft", "maxstorage"),
    "normal_storage_acft": ("normalstorageacreft", "normalstorage"),
    "surface_area_acres": ("surfaceareaacres", "surfacearea"),
    "drainage_area_sqmi": ("drainageareasqmiles", "drainageareasqmi", "drainagearea"),
    "max_discharge_cfs": ("maxdischargecubicftsecond", "maxdischargecfs", "maxdischarge"),
    "year_completed": ("yearcompleted",),
    "hazard_potential": ("hazardpotentialclassification", "hazardpotential", "hazard"),
    "condition_assessment": ("conditionassessment",),
    "eap_prepared": ("eapprepared", "eap"),
    "eap_last_revision": ("eaplastrevisiondate", "eaplastrevdate"),
    "last_inspection": ("lastinspectiondate", "inspectiondate"),
    "state_regulatory_agency": ("stateregulatoryagency",),
    "spillway_type": ("spillwaytype",),
}

FLOAT_FIELDS = {
    "distance_to_city_mi", "height_ft", "length_ft", "nid_storage_acft", "max_storage_acft",
    "normal_storage_acft", "surface_area_acres", "drainage_area_sqmi", "max_discharge_cfs",
}  # fmt: skip
DATE_FIELDS = {"eap_last_revision", "last_inspection"}
TEXT_LIMITS = {f.name: f.max_length for f in NIDDam._meta.fields if getattr(f, "max_length", None)}


def normalise_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text.lower() in {"na", "n/a", "null", "none", "-"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_int(value: str | None) -> int | None:
    number = parse_float(value)
    if number is None:
        return None
    return int(number) if 0 < number < 10000 else None


def parse_date(value: str | None) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    text = text.split("T")[0].split(" ")[0]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d-%b-%Y", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    if re.fullmatch(r"\d{4}", text):
        return date(int(text), 1, 1)
    return None


def parse_state(value: str | None, nid_id: str = "") -> str:
    text = (value or "").strip()
    if text.upper() in STATE_CODES:
        return text.upper()
    if text.lower() in STATE_NAMES:
        return STATE_NAMES[text.lower()]
    prefix = nid_id[:2].upper()
    return prefix if prefix in STATE_CODES else ""


@dataclass
class ColumnMap:
    """Resolved mapping from model field to the CSV header that feeds it."""

    columns: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_header(cls, header: Iterable[str]) -> ColumnMap:
        normalised = {normalise_header(h): h for h in header}
        columns = {}
        for field_name, aliases in COLUMN_ALIASES.items():
            for alias in aliases:
                if alias in normalised:
                    columns[field_name] = normalised[alias]
                    break
        return cls(columns)

    @property
    def is_nid(self) -> bool:
        return "nid_id" in self.columns and "latitude" in self.columns and "longitude" in self.columns

    def get(self, row: dict[str, str], field_name: str) -> str:
        column = self.columns.get(field_name)
        return (row.get(column) or "").strip() if column else ""


def iter_rows(stream: io.TextIOBase) -> tuple[ColumnMap, Iterator[dict[str, str]]]:
    """Find the header row (skipping any title lines) and iterate data rows."""
    reader = csv.reader(stream)
    for _ in range(10):
        try:
            header = next(reader)
        except StopIteration:
            break
        columns = ColumnMap.from_header(header)
        if columns.is_nid:
            rows = (dict(zip(header, values, strict=False)) for values in reader if any(values))
            return columns, rows
    raise ValueError("No NID header row found: expected columns such as 'NID ID', 'Latitude' and 'Longitude'.")


def row_to_fields(columns: ColumnMap, row: dict[str, str]) -> dict | None:
    nid_id = columns.get(row, "nid_id").upper()
    if not nid_id:
        return None
    values: dict = {"nid_id": nid_id[:12]}
    for field_name in COLUMN_ALIASES:
        if field_name in {"nid_id", "latitude", "longitude"}:
            continue
        raw = columns.get(row, field_name)
        if field_name in FLOAT_FIELDS:
            values[field_name] = parse_float(raw)
        elif field_name in DATE_FIELDS:
            values[field_name] = parse_date(raw)
        elif field_name == "year_completed":
            values[field_name] = parse_int(raw)
        elif field_name == "hazard_potential":
            values[field_name] = normalize_hazard(raw)
        elif field_name == "state":
            values[field_name] = parse_state(raw, nid_id)
        else:
            limit = TEXT_LIMITS.get(field_name)
            values[field_name] = raw[:limit] if limit else raw
    lat = parse_float(columns.get(row, "latitude"))
    lon = parse_float(columns.get(row, "longitude"))
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        values["location"] = Point(lon, lat, srid=4326)
    else:
        values["location"] = None
    values["raw"] = {k: v for k, v in row.items() if k}
    return values


@dataclass
class ImportResult:
    rows: int = 0
    imported: int = 0
    skipped: int = 0


def import_nid_csv(stream: io.TextIOBase, *, states: set[str] | None = None, batch_size: int = 2000) -> ImportResult:
    """Upsert NID rows from a CSV stream. Returns counts."""
    columns, rows = iter_rows(stream)
    result = ImportResult()
    update_fields = [f for f in COLUMN_ALIASES if f not in {"nid_id", "latitude", "longitude"}]
    update_fields += ["location", "raw"]
    batch: list[NIDDam] = []

    def flush() -> None:
        if not batch:
            return
        with transaction.atomic():
            NIDDam.objects.bulk_create(
                batch, update_conflicts=True, unique_fields=["nid_id"], update_fields=update_fields
            )
        result.imported += len(batch)
        batch.clear()

    for row in rows:
        result.rows += 1
        values = row_to_fields(columns, row)
        if values is None or (states and values["state"] not in states):
            result.skipped += 1
            continue
        batch.append(NIDDam(**values))
        if len(batch) >= batch_size:
            flush()
    flush()
    log.info("NID import: %s rows, %s imported, %s skipped", result.rows, result.imported, result.skipped)
    return result


def search(query: str, *, state: str = "", limit: int = 20):
    from django.db.models import Q

    query = (query or "").strip()
    qs = NIDDam.objects.all()
    if state:
        qs = qs.filter(state=state.upper())
    if not query:
        return qs.none() if not state else qs.order_by("name")[:limit]
    exact = qs.filter(nid_id__iexact=query)
    if exact.exists():
        return exact[:1]
    terms = Q(name__icontains=query) | Q(other_names__icontains=query) | Q(nid_id__istartswith=query)
    terms |= Q(county__icontains=query) | Q(river__icontains=query) | Q(owner_names__icontains=query)
    return qs.filter(terms).order_by("name")[:limit]
