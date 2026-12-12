import pytest
from django.urls import reverse

from damready.dams.models import County, Dam
from damready.inundation.services import update_downstream_counties
from damready.plans.models import EmergencyActionPlan
from tests.conftest import DAM_LAT, DAM_LON, square


def test_manual_dam_entry(client_owner, organization):
    response = client_owner.post(
        reverse("dams:manual"),
        {
            "name": "Back Forty Pond Dam",
            "latitude": "43.1",
            "longitude": "-89.5",
            "state": "wi",
            "hazard_class": "significant",
        },
    )
    dam = Dam.objects.get(name="Back Forty Pond Dam")
    assert response.status_code == 302
    assert dam.organization == organization
    assert dam.state == "WI"
    assert dam.location.y == pytest.approx(43.1)
    assert EmergencyActionPlan.objects.filter(dam=dam, template_code="WI").exists()


def test_edit_dam(client_owner, dam):
    url = reverse("dams:edit", args=[dam.pk])
    assert client_owner.get(url).status_code == 200
    response = client_owner.post(
        url,
        {
            "name": dam.name,
            "latitude": "43.5",
            "longitude": "-89.9",
            "state": "WI",
            "hazard_class": "high",
            "directions": "New directions",
        },
    )
    assert response.status_code == 302
    dam.refresh_from_db()
    assert dam.directions == "New directions"
    assert dam.location.y == pytest.approx(43.5)


@pytest.mark.parametrize(
    "name, kwargs",
    [
        ("dams:detail", lambda d, p: [d.pk]),
        ("dams:edit", lambda d, p: [d.pk]),
        ("plans:detail", lambda d, p: [p.pk]),
        ("plans:contacts", lambda d, p: [p.pk]),
        ("plans:calltree", lambda d, p: [p.pk, "nonfailure"]),
        ("plans:calltree_api", lambda d, p: [p.pk, "nonfailure"]),
        ("inundation:editor", lambda d, p: [p.pk]),
        ("inundation:features", lambda d, p: [p.pk]),
        ("upkeep:overview", lambda d, p: [p.pk]),
        ("documents:plan_pdf", lambda d, p: [p.pk]),
        ("documents:field_card", lambda d, p: [p.pk]),
    ],
)
def test_other_organizations_get_404(client, outsider, dam, plan, name, kwargs):
    client.force_login(outsider)
    assert client.get(reverse(name, args=kwargs(dam, plan))).status_code == 404


def test_anonymous_users_are_sent_to_login(client, plan):
    response = client.get(reverse("plans:detail", args=[plan.pk]))
    assert response.status_code == 302 and "/accounts/login/" in response.url


def test_viewer_can_read_but_not_edit(client, viewer, dam, plan):
    client.force_login(viewer)
    assert client.get(reverse("plans:detail", args=[plan.pk])).status_code == 200
    assert client.get(reverse("dams:edit", args=[dam.pk])).status_code == 403
    assert client.get(reverse("plans:settings", args=[plan.pk])).status_code == 403


def test_downstream_counties_from_flood_map(plan, dam, flood_map):
    County.objects.create(geoid="55901", name="Juniper", state="WI", geom=square(DAM_LON - 0.05, DAM_LAT + 0.05, 0.06))
    County.objects.create(geoid="55902", name="Kettle", state="WI", geom=square(DAM_LON + 0.01, DAM_LAT, 0.2))
    County.objects.create(geoid="55903", name="Far Away", state="WI", geom=square(-80, 40, 0.1))
    counties = update_downstream_counties(dam)
    assert [c.name for c in counties] == ["Juniper", "Kettle"]
    dam.refresh_from_db()
    assert dam.downstream_county_label() == "Juniper, WI; Kettle, WI"


def test_downstream_label_falls_back_to_dam_county(dam):
    assert update_downstream_counties(dam) == []
    assert dam.downstream_county_label() == "Juniper County, WI"


def test_load_counties_command(db, tmp_path):
    import json

    from django.core.management import call_command

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"GEOID": "55111", "NAME": "Sauk", "STATEFP": "55"},
                "geometry": {"type": "Polygon", "coordinates": [[[-90, 43], [-89.6, 43], [-89.6, 43.6], [-90, 43]]]},
            },
            {
                "type": "Feature",
                "properties": {"GEOID": "44009", "NAME": "Washington", "STUSPS": "RI"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[-71.8, 41.3], [-71.4, 41.3], [-71.4, 41.6], [-71.8, 41.3]]],
                },
            },
        ],
    }
    path = tmp_path / "counties.geojson"
    path.write_text(json.dumps(geojson))
    call_command("load_counties", str(path), "--state", "WI")
    assert list(County.objects.values_list("name", "state")) == [("Sauk", "WI")]
    call_command("load_counties", str(path))
    assert County.objects.get(geoid="44009").state == "RI"
