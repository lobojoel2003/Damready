"""Import flood-inundation boundaries from DSS-WISE Lite and other sources.

Accepted uploads:

* a ``.zip`` package (for example the DSS-WISE Lite results download), holding
  shapefiles, KML/KMZ, GeoJSON or GeoPackage layers. Raster grids in the
  package are ignored; the polygon layer that best looks like a flood
  boundary is used.
* a single ``.kmz``, ``.kml``, ``.geojson``/``.json`` or ``.gpkg`` file.

All polygons of the chosen layer are merged into one multipolygon in WGS 84.
Files are read in place through GDAL's virtual file systems, never extracted,
so archive paths cannot escape the upload.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from django.contrib.gis.gdal import DataSource, GDALException, SpatialReference
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon, Polygon

VECTOR_SUFFIXES = {".shp", ".kml", ".geojson", ".json", ".gpkg"}
UPLOAD_SUFFIXES = {".zip", ".kmz", ".kml", ".geojson", ".json", ".gpkg"}
BOUNDARY_HINTS = ("boundary", "extent", "inund", "flood", "outline", "polygon", "footprint")
AVOID_HINTS = ("depth", "arrival", "velocity", "grid", "raster", "point", "structure", "building")
MAX_VERTICES = 25_000
WGS84 = SpatialReference(4326)


class FloodMapError(ValueError):
    pass


@dataclass
class ImportedBoundary:
    boundary: MultiPolygon
    layer: str
    feature_count: int


def _sources(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix not in UPLOAD_SUFFIXES:
        raise FloodMapError(f"Unsupported file type {suffix or '(none)'}: upload a .zip, .kmz, .kml or .geojson file.")
    if suffix in {".zip", ".kmz"}:
        try:
            with zipfile.ZipFile(path) as archive:
                members = archive.namelist()
        except zipfile.BadZipFile as exc:
            raise FloodMapError("The file is not a valid zip archive.") from exc
        found = []
        for member in members:
            pure = PurePosixPath(member)
            if pure.is_absolute() or ".." in pure.parts or pure.name.startswith("._"):
                continue
            if pure.suffix.lower() in VECTOR_SUFFIXES:
                found.append(f"/vsizip/{path}/{member}")
            elif pure.suffix.lower() == ".kmz":
                found.append(f"/vsizip//vsizip/{path}/{member}")
        if not found:
            raise FloodMapError("No shapefile, KML or GeoJSON layer was found in the archive.")
        return found
    return [str(path)]


def _score(name: str) -> int:
    lowered = name.lower()
    score = sum(3 for hint in BOUNDARY_HINTS if hint in lowered)
    score -= sum(4 for hint in AVOID_HINTS if hint in lowered)
    return score


def _layer_polygons(layer) -> list[GEOSGeometry]:
    polygons: list[GEOSGeometry] = []
    for feature in layer:
        try:
            geom = feature.geom
        except (GDALException, TypeError):
            continue
        if geom is None:
            continue
        if geom.srs is None:
            geom.srs = WGS84
        try:
            geom.transform(WGS84)
        except GDALException:
            continue
        geos = geom.geos
        geos.srid = 4326
        if geos.geom_type in {"Polygon", "MultiPolygon"}:
            polygons.append(geos)
        elif geos.geom_type == "GeometryCollection":
            polygons.extend(g for g in geos if g.geom_type in {"Polygon", "MultiPolygon"})
    return polygons


def _as_multipolygon(geom: GEOSGeometry) -> MultiPolygon:
    if not geom.valid:
        geom = geom.make_valid()
    if geom.geom_type == "Polygon":
        geom = MultiPolygon(geom, srid=4326)
    elif geom.geom_type == "GeometryCollection":
        parts: list[Polygon] = []
        for part in geom:
            if part.geom_type == "Polygon":
                parts.append(part)
            elif part.geom_type == "MultiPolygon":
                parts.extend(part)
        geom = MultiPolygon(*parts, srid=4326)
    if geom.geom_type != "MultiPolygon" or geom.empty:
        raise FloodMapError("The flood boundary has no area.")
    geom.srid = 4326
    return geom


def read_flood_boundary(path: Path) -> ImportedBoundary:
    candidates: list[tuple[int, str, list[GEOSGeometry]]] = []
    for source in _sources(Path(path)):
        try:
            datasource = DataSource(source)
        except GDALException:
            continue
        for layer in datasource:
            polygons = _layer_polygons(layer)
            if polygons:
                label = f"{PurePosixPath(source.split('/vsizip/')[-1]).name}:{layer.name}"
                candidates.append((_score(label), label, polygons))
    if not candidates:
        raise FloodMapError("No polygon layer was found. Upload the flood boundary (extent) layer.")
    candidates.sort(key=lambda c: (-c[0], -len(c[2])))
    _score_value, label, polygons = candidates[0]
    merged = (
        polygons[0]
        if len(polygons) == 1
        else MultiPolygon(
            *[p for g in polygons for p in (g if g.geom_type == "MultiPolygon" else [g])], srid=4326
        ).unary_union
    )
    boundary = _as_multipolygon(merged)
    if boundary.num_coords > MAX_VERTICES:
        boundary = _as_multipolygon(boundary.simplify(0.00005, preserve_topology=True))
    return ImportedBoundary(boundary=boundary, layer=label, feature_count=len(polygons))
