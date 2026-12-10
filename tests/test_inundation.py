import json
import shutil
import subprocess
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from damready.inundation.importer import FloodMapError, read_flood_boundary
from damready.inundation.models import AtRiskFeature, InundationMap
from tests.conftest import DAM_LAT, DAM_LON

POLYGON = [[[DAM_LON, DAM_LAT], [DAM_LON + 0.05, DAM_LAT], [DAM_LON + 0.05, DAM_LAT - 0.03], [DAM_LON, DAM_LAT]]]
GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        {"type": "Feature", "properties": {"name": "a"}, "geometry": {"type": "Polygon", "coordinates": POLYGON}},
        {
            "type": "Feature",
            "properties": {"name": "b"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [DAM_LON + 0.04, DAM_LAT - 0.02],
                        [DAM_LON + 0.1, DAM_LAT - 0.02],
                        [DAM_LON + 0.1, DAM_LAT - 0.06],
                        [DAM_LON + 0.04, DAM_LAT - 0.02],
                    ]
                ],
            },
        },
        {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [DAM_LON, DAM_LAT]}},
    ],
}
KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Flood extent</name>
<Polygon><outerBoundaryIs><LinearRing><coordinates>
-89.93,43.47,0 -89.88,43.47,0 -89.88,43.44,0 -89.93,43.47,0
</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark></Document></kml>"""


def write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content) if isinstance(content, str) else path.write_bytes(content)
    return path


def test_geojson_polygons_are_merged(tmp_path):
    result = read_flood_boundary(write(tmp_path, "flood.geojson", json.dumps(GEOJSON)))
    assert result.feature_count == 2
    assert result.boundary.geom_type == "MultiPolygon"
    assert result.boundary.srid == 4326
    assert result.boundary.valid
    assert result.boundary.area > 0


def test_kml_and_kmz(tmp_path):
    assert read_flood_boundary(write(tmp_path, "flood.kml", KML)).feature_count == 1
    kmz = tmp_path / "flood.kmz"
    with zipfile.ZipFile(kmz, "w") as archive:
        archive.writestr("doc.kml", KML)
    assert read_flood_boundary(kmz).boundary.num_geom == 1


def test_zip_prefers_boundary_layer(tmp_path):
    package = tmp_path / "dsswise-results.zip"
    small = {"type": "FeatureCollection", "features": GEOJSON["features"][:1]}
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("results/max_depth_points.geojson", json.dumps(GEOJSON))
        archive.writestr("results/flood_boundary.geojson", json.dumps(small))
        archive.writestr("results/max_depth.tif", b"not really a raster")
        archive.writestr("../evil.geojson", json.dumps(GEOJSON))
    result = read_flood_boundary(package)
    assert "flood_boundary" in result.layer
    assert result.feature_count == 1


@pytest.mark.skipif(shutil.which("ogr2ogr") is None, reason="needs GDAL's ogr2ogr to build a shapefile")
def test_zipped_shapefile_in_another_projection(tmp_path):
    source = write(tmp_path, "src.geojson", json.dumps({**GEOJSON, "features": GEOJSON["features"][:1]}))
    shp_dir = tmp_path / "shp"
    shp_dir.mkdir()
    subprocess.run(
        ["ogr2ogr", "-t_srs", "EPSG:26916", str(shp_dir / "Inundation_Boundary.shp"), str(source)], check=True
    )
    package = tmp_path / "package.zip"
    with zipfile.ZipFile(package, "w") as archive:
        for file in shp_dir.iterdir():
            archive.write(file, f"DSS-WISE/{file.name}")
    result = read_flood_boundary(package)
    minx, _miny, _maxx, maxy = result.boundary.extent
    assert minx == pytest.approx(DAM_LON, abs=1e-4)
    assert maxy == pytest.approx(DAM_LAT, abs=1e-4)


@pytest.mark.parametrize(
    "name, content, message",
    [
        ("flood.txt", "hello", "Unsupported file type"),
        ("flood.zip", b"not a zip", "not a valid zip"),
        (
            "flood.geojson",
            json.dumps({"type": "FeatureCollection", "features": [GEOJSON["features"][2]]}),
            "No polygon",
        ),
    ],
)
def test_bad_uploads(tmp_path, name, content, message):
    with pytest.raises(FloodMapError, match=message):
        read_flood_boundary(write(tmp_path, name, content))


def test_empty_zip(tmp_path):
    package = tmp_path / "empty.zip"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("readme.txt", "nothing here")
    with pytest.raises(FloodMapError, match="No shapefile"):
        read_flood_boundary(package)


def test_upload_view_creates_map(client_owner, plan):
    upload = SimpleUploadedFile("flood.geojson", json.dumps(GEOJSON).encode(), content_type="application/geo+json")
    response = client_owner.post(
        reverse("inundation:upload", args=[plan.pk]),
        {"name": "Sunny-day breach", "source": "dsswise", "scenario": "sunny_day", "upload": upload},
    )
    assert response.status_code == 302
    flood = InundationMap.objects.get(plan=plan)
    assert flood.source_file.name.endswith("flood.geojson")
    assert flood.area_sq_mi > 1
    assert flood.reach_miles > 3


def test_upload_view_reports_errors(client_owner, plan):
    upload = SimpleUploadedFile("flood.txt", b"nope")
    response = client_owner.post(
        reverse("inundation:upload", args=[plan.pk]),
        {"name": "x", "source": "dsswise", "scenario": "sunny_day", "upload": upload},
        follow=True,
    )
    assert b"Upload a .zip" in response.content
    assert not InundationMap.objects.exists()


def test_delete_map(client_owner, plan, flood_map):
    client_owner.post(reverse("inundation:delete_map", args=[plan.pk, flood_map.pk]))
    assert not InundationMap.objects.exists()


def test_feature_api_crud(client_owner, plan, contacts):
    url = reverse("inundation:features", args=[plan.pk])
    created = client_owner.post(
        url,
        json.dumps(
            {
                "geometry": {"type": "Point", "coordinates": [DAM_LON + 0.01, DAM_LAT - 0.01]},
                "properties": {
                    "kind": "home",
                    "name": "Miller farmhouse",
                    "occupants": "4",
                    "arrival_minutes": "6",
                    "contact": str(contacts["miller"].pk),
                },
            }
        ),
        content_type="application/json",
    )
    assert created.status_code == 201
    feature_id = created.json()["id"]
    feature = AtRiskFeature.objects.get(pk=feature_id)
    assert feature.contact == contacts["miller"] and feature.occupants == 4

    road = client_owner.post(
        url,
        json.dumps(
            {
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[DAM_LON, DAM_LAT - 0.01], [DAM_LON + 0.02, DAM_LAT]],
                },
                "properties": {"kind": "road", "name": "Willow Creek Rd", "arrival_minutes": "2"},
            }
        ),
        content_type="application/json",
    )
    assert road.status_code == 201

    collection = client_owner.get(url).json()
    assert [f["properties"]["number"] for f in collection["features"]] == [1, 2]
    assert collection["features"][0]["properties"]["name"] == "Willow Creek Rd"  # reached first

    detail = reverse("inundation:feature", args=[plan.pk, feature_id])
    patched = client_owner.patch(
        detail, json.dumps({"properties": {"name": "Miller home"}}), content_type="application/json"
    )
    assert patched.json()["properties"]["name"] == "Miller home"
    assert patched.json()["properties"]["contact"] == contacts["miller"].pk
    assert client_owner.delete(detail).status_code == 200
    assert not AtRiskFeature.objects.filter(pk=feature_id).exists()


@pytest.mark.parametrize(
    "payload",
    [
        {"geometry": {"type": "Polygon", "coordinates": POLYGON}, "properties": {"kind": "home", "name": "x"}},
        {"geometry": {"type": "Point", "coordinates": "nope"}, "properties": {"kind": "home", "name": "x"}},
        {"geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {"kind": "spaceship", "name": "x"}},
        {"geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {"kind": "home"}},
    ],
)
def test_feature_api_validation(client_owner, plan, payload):
    url = reverse("inundation:features", args=[plan.pk])
    response = client_owner.post(url, json.dumps(payload), content_type="application/json")
    assert response.status_code == 400
    assert "error" in response.json()


def test_feature_contact_must_be_in_organization(client_owner, plan, db):
    from damready.core.models import Organization
    from tests.conftest import make_contact

    stranger = make_contact(Organization.objects.create(name="Other"), "other", "Stranger")
    url = reverse("inundation:features", args=[plan.pk])
    response = client_owner.post(
        url,
        json.dumps({"geometry": {"type": "Point", "coordinates": [0, 0]},
                    "properties": {"kind": "home", "name": "x", "contact": stranger.pk}}),
        content_type="application/json",
    )  # fmt: skip
    assert response.status_code == 201
    assert response.json()["properties"]["contact"] is None


def test_editor_and_geojson(client_owner, plan, flood_map):
    response = client_owner.get(reverse("inundation:editor", args=[plan.pk]))
    assert response.status_code == 200
    assert b"Sunny-day breach" in response.content
    data = client_owner.get(reverse("inundation:geojson", args=[plan.pk])).json()
    assert data["dam"]["name"] == "Willow Creek Dam"
    assert data["inundation"]["features"][0]["geometry"]["type"] == "MultiPolygon"
