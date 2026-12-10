from __future__ import annotations

from pathlib import Path

from django.contrib.gis.gdal import DataSource, OGRGeometry
from django.contrib.gis.geos import MultiPolygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from damready.dams.models import County
from damready.dams.nid import STATE_CODES

STATE_FIPS = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
    "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
    "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
    "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY", "60": "AS", "66": "GU", "69": "MP", "72": "PR", "78": "VI",
}  # fmt: skip


def _field(feature, *names: str) -> str:
    for name in names:
        if name in feature.fields:
            return str(feature.get(name) or "")
    return ""


class Command(BaseCommand):
    help = (
        "Load US county boundaries (for example the Census cartographic boundary file "
        "cb_2024_us_county_500k.zip) so Damready can name the counties in a flood path."
    )

    def add_arguments(self, parser):
        parser.add_argument("path", help="Shapefile, zipped shapefile or GeoJSON of county boundaries.")
        parser.add_argument("--state", action="append", default=[], help="Only load these states.")

    def handle(self, *args, path, state=(), **options):
        file_path = Path(path)
        if not file_path.exists():
            raise CommandError(f"No such file: {file_path}")
        source = f"/vsizip/{file_path}" if file_path.suffix.lower() == ".zip" else str(file_path)
        states = {s.upper() for s in state}
        layer = DataSource(source)[0]
        loaded = 0
        with transaction.atomic():
            for feature in layer:
                geoid = _field(feature, "GEOID", "geoid", "GEO_ID")[-5:]
                abbr = _field(feature, "STUSPS", "stusps", "STATE_ABBR")
                if abbr not in STATE_CODES:
                    abbr = STATE_FIPS.get(_field(feature, "STATEFP", "statefp", "STATE")[:2] or geoid[:2], "")
                if not geoid or (states and abbr not in states):
                    continue
                geom: OGRGeometry = feature.geom
                geom.transform(4326)
                geos = geom.geos
                if geos.geom_type == "Polygon":
                    geos = MultiPolygon(geos, srid=4326)
                County.objects.update_or_create(
                    geoid=geoid,
                    defaults={"name": _field(feature, "NAME", "name"), "state": abbr, "geom": geos},
                )
                loaded += 1
        self.stdout.write(self.style.SUCCESS(f"Loaded {loaded} counties."))
