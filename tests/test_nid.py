import io
from datetime import date
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from damready.dams import nid
from damready.dams.models import Dam, NIDDam, normalize_hazard
from damready.plans.models import EmergencyActionPlan

SAMPLE = Path(__file__).resolve().parents[1] / "damready" / "dams" / "fixtures" / "nid_sample.csv"


@pytest.fixture
def sample(db):
    with SAMPLE.open(encoding="utf-8", newline="") as stream:
        return nid.import_nid_csv(stream)


def test_import_skips_title_line_and_reads_rows(sample):
    assert sample.rows == 7
    assert sample.imported == 7
    dam = NIDDam.objects.get(nid_id="WI90001")
    assert dam.name == "Willow Creek Dam"
    assert dam.state == "WI"  # full state name normalised
    assert dam.county == "Juniper"
    assert dam.hazard_potential == "high"
    assert dam.height_ft == 28
    assert dam.max_storage_acft == 1210
    assert dam.year_completed == 1958
    assert dam.last_inspection == date(2024, 6, 12)
    assert dam.location.x == pytest.approx(-89.9314)
    assert dam.location.y == pytest.approx(43.4721)
    assert dam.raw["River or Stream Name"] == "Willow Creek"


def test_reimport_updates_instead_of_duplicating(sample):
    csv_text = SAMPLE.read_text(encoding="utf-8").replace("Willow Creek Dam,", "Willow Creek Dam (renamed),", 1)
    result = nid.import_nid_csv(io.StringIO(csv_text))
    assert result.imported == 7
    assert NIDDam.objects.count() == 7
    assert NIDDam.objects.get(nid_id="WI90001").name == "Willow Creek Dam (renamed)"


def test_state_filter(db):
    with SAMPLE.open(encoding="utf-8", newline="") as stream:
        result = nid.import_nid_csv(stream, states={"RI"})
    assert result.imported == 2
    assert result.skipped == 5
    assert set(NIDDam.objects.values_list("state", flat=True)) == {"RI"}


def test_legacy_headers(db):
    legacy = (
        "NIDID,DAM_NAME,STATE,COUNTY,LATITUDE,LONGITUDE,NID_HEIGHT,MAX_STORAGE,HAZARD,YEAR_COMPLETED\n"
        "ZZ00001,Legacy Dam,TX,Travis,30.1,-97.7,40,5000,S,1950\n"
        "TX00002,No Location Dam,,Travis,,,,,L,\n"
    )
    result = nid.import_nid_csv(io.StringIO(legacy))
    assert result.imported == 2
    legacy_dam = NIDDam.objects.get(nid_id="ZZ00001")
    assert legacy_dam.state == "TX"
    assert legacy_dam.hazard_potential == "significant"
    assert legacy_dam.height_ft == 40
    no_location = NIDDam.objects.get(nid_id="TX00002")
    assert no_location.location is None
    assert no_location.state == "TX"  # from the NID ID prefix


def test_missing_header_is_rejected(db):
    with pytest.raises(ValueError, match="No NID header"):
        nid.import_nid_csv(io.StringIO("a,b,c\n1,2,3\n"))


@pytest.mark.parametrize(
    "value, expected",
    [("1,210", 1210.0), ("", None), ("N/A", None), ("abc", None), ("12.5", 12.5)],
)
def test_parse_float(value, expected):
    assert nid.parse_float(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2024-06-12", date(2024, 6, 12)),
        ("06/12/2024", date(2024, 6, 12)),
        ("2024-06-12T00:00:00", date(2024, 6, 12)),
        ("1999", date(1999, 1, 1)),
        ("soon", None),
        ("", None),
    ],
)
def test_parse_date(value, expected):
    assert nid.parse_date(value) == expected


def test_parse_int_rejects_nonsense_years():
    assert nid.parse_int("1958") == 1958
    assert nid.parse_int("0") is None
    assert nid.parse_int("99999") is None


@pytest.mark.parametrize(
    "value, expected", [("High", "high"), ("S", "significant"), ("low", "low"), ("", "undetermined")]
)
def test_normalize_hazard(value, expected):
    assert normalize_hazard(value) == expected


def test_search(sample):
    assert [d.nid_id for d in nid.search("WI90003")] == ["WI90003"]
    names = [d.name for d in nid.search("willow")]
    assert "Willow Creek Dam" in names
    assert all(d.state == "RI" for d in nid.search("", state="RI"))
    assert list(nid.search("")) == []
    assert [d.nid_id for d in nid.search("Juniper", state="WI")] == ["WI90004", "WI90003", "WI90001"]


def test_import_command(db):
    out = io.StringIO()
    call_command("import_nid", str(SAMPLE), "--state", "wi", stdout=out)
    assert "imported 5" in out.getvalue()
    with pytest.raises(CommandError):
        call_command("import_nid", "/no/such/file.csv")
    with pytest.raises(CommandError):
        call_command("import_nid")


def test_search_api_requires_membership(client, outsider, sample, user):
    client.force_login(user)
    response = client.get(reverse("dams:nid_search"), {"q": "willow"})
    assert response.status_code == 200
    results = response.json()["results"]
    assert results[0]["nid_id"] in {"WI90001", "WI90004"}
    assert {"lat", "lon", "hazard", "eap_prepared"} <= set(results[0])


def test_claim_creates_dam_and_plan_with_state_template(client_owner, organization, sample):
    response = client_owner.post(reverse("dams:claim"), {"nid_id": "wi90001"})
    dam = Dam.objects.get(organization=organization, nid_id="WI90001")
    plan = EmergencyActionPlan.objects.get(dam=dam)
    assert response.status_code == 302
    assert response.url == plan.get_absolute_url()
    assert plan.template_code == "WI"
    assert dam.hazard_class == "high"
    assert dam.nearest_city == "Alder Falls"
    assert dam.nid_record.nid_id == "WI90001"
    # claiming again does not duplicate
    client_owner.post(reverse("dams:claim"), {"nid_id": "WI90001"})
    assert Dam.objects.filter(organization=organization, nid_id="WI90001").count() == 1


def test_claim_rhode_island_dam_uses_ri_template(client_owner, sample):
    client_owner.post(reverse("dams:claim"), {"nid_id": "RI90002"})
    assert EmergencyActionPlan.objects.get(dam__nid_id="RI90002").template_code == "RI"


def test_viewer_cannot_claim(client, viewer, sample):
    client.force_login(viewer)
    assert client.post(reverse("dams:claim"), {"nid_id": "WI90001"}).status_code == 403


def test_refresh_from_nid_keeps_owner_text(client_owner, organization, sample):
    client_owner.post(reverse("dams:claim"), {"nid_id": "WI90001"})
    dam = Dam.objects.get(nid_id="WI90001")
    dam.directions = "Gate code 4417"
    dam.height_ft = 1
    dam.save()
    client_owner.post(reverse("dams:refresh", args=[dam.pk]))
    dam.refresh_from_db()
    assert dam.height_ft == 28
    assert dam.directions == "Gate code 4417"


def test_new_dam_page(client_owner, sample):
    response = client_owner.get(reverse("dams:new"))
    assert response.status_code == 200
    assert b"7 dams loaded" in response.content
