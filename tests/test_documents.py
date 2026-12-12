import io

import pytest
from django.contrib.gis.geos import LineString, Point
from django.urls import reverse
from PIL import Image

from damready.documents import pdf, staticmap
from damready.inundation.models import AtRiskFeature
from damready.plans import calltree
from tests.conftest import DAM_LAT, DAM_LON


@pytest.fixture
def full_plan(plan, contacts, flood_map):
    for level in plan.template.level_codes:
        calltree.seed_from_template(plan, level)
    AtRiskFeature.objects.create(
        plan=plan, kind="home", name="Miller farmhouse", geom=Point(DAM_LON + 0.01, DAM_LAT - 0.01, srid=4326),
        arrival_minutes=6, occupants=4, contact=contacts["miller"],
    )  # fmt: skip
    AtRiskFeature.objects.create(
        plan=plan, kind="road", name="Willow Creek Rd", arrival_minutes=3,
        geom=LineString((DAM_LON, DAM_LAT - 0.005), (DAM_LON + 0.02, DAM_LAT - 0.004), srid=4326),
    )  # fmt: skip
    return plan


def test_plan_pdf_contains_template_sections(full_plan):
    html = pdf.render_plan_html(full_plan)
    for entry in pdf.section_entries(full_plan):
        if entry["opts"]["show_heading"]:
            assert entry["section"].heading in html, entry["section"].heading
    assert "Wisconsin Department of Natural Resources" in html
    assert "Level 1: Failure imminent or has happened" in html
    assert "Miller farmhouse" in html
    assert "data:image/png;base64," in html  # the static map
    data = pdf.render_plan_pdf(full_plan)
    assert data.startswith(b"%PDF")


def test_plan_pdf_without_map_or_contacts(plan):
    html = pdf.render_plan_html(plan)
    assert "No flood map has been added" in html
    assert "No flowchart has been built for this level yet" in html
    assert pdf.render_plan_pdf(plan).startswith(b"%PDF")


def test_section_text_overrides(full_plan):
    full_plan.section_text = {"purpose": "Our own purpose statement."}
    full_plan.level_actions = {"imminent": "Run.\nCall 911."}
    full_plan.save()
    html = pdf.render_plan_html(full_plan)
    assert "Our own purpose statement." in html
    assert full_plan.actions_for("imminent") == ["Run.", "Call 911."]


def test_field_card_is_one_page(full_plan):
    assert pdf.field_card_page_count(full_plan) == 1
    assert pdf.render_field_card_pdf(full_plan).startswith(b"%PDF")
    html = pdf.render_field_card_html(full_plan)
    assert "Dam failing? Call 911." in html
    assert "Willow Creek Rd" in html  # first reached by the flood


def test_static_map_renders_png_without_network(full_plan, settings):
    settings.DAMREADY_PDF_BASEMAP = False
    png = staticmap.render_plan_map(full_plan, 400, 300)
    image = Image.open(io.BytesIO(png))
    assert image.size == (800, 600)  # drawn at 2x for print


def test_static_map_falls_back_when_tiles_fail(full_plan, settings, monkeypatch):
    import requests

    settings.DAMREADY_PDF_BASEMAP = True

    def boom(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(staticmap.requests, "get", boom)
    png = staticmap.render_plan_map(full_plan, 300, 200)
    assert Image.open(io.BytesIO(png)).size == (600, 400)


def test_static_map_uses_and_caches_tiles(full_plan, settings, monkeypatch):
    settings.DAMREADY_PDF_BASEMAP = True
    tile = io.BytesIO()
    Image.new("RGB", (256, 256), (200, 220, 200)).save(tile, format="PNG")
    calls = []

    class Response:
        content = tile.getvalue()

        def raise_for_status(self):
            return None

    def fake_get(url, **kwargs):
        calls.append(url)
        return Response()

    monkeypatch.setattr(staticmap.requests, "get", fake_get)
    staticmap.render_plan_map(full_plan, 300, 200)
    first = len(calls)
    assert first > 0
    staticmap.render_plan_map(full_plan, 300, 200)
    assert len(calls) == first  # second render served from the tile cache


def test_projection_round_numbers():
    x, y = staticmap.lonlat_to_pixel(0, 0, 0)
    assert (x, y) == pytest.approx((128, 128))
    assert staticmap.metres_per_pixel(0, 0) == pytest.approx(156543.03, rel=1e-4)


def test_pdf_views(client_owner, full_plan):
    response = client_owner.get(reverse("documents:plan_pdf", args=[full_plan.pk]))
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith("inline")
    assert response.content.startswith(b"%PDF")
    card = client_owner.get(reverse("documents:field_card", args=[full_plan.pk]), {"download": 1})
    assert card["Content-Disposition"].startswith("attachment")
    assert "Willow-Creek-Dam-field-card" in card["Content-Disposition"]
    html = client_owner.get(reverse("documents:plan_pdf", args=[full_plan.pk]), {"html": 1})
    assert html["Content-Type"].startswith("text/html")


@pytest.mark.parametrize("code", ["RI", "FEMA"])
def test_other_templates_render_and_field_card_fits(full_plan, code):
    full_plan.template_code = code
    full_plan.save()
    html = pdf.render_plan_html(full_plan)
    for entry in pdf.section_entries(full_plan):
        if entry["opts"]["show_heading"]:
            assert entry["section"].heading in html, entry["section"].heading
    assert pdf.field_card_page_count(full_plan) == 1
    assert pdf.render_plan_pdf(full_plan).startswith(b"%PDF")


def test_rhode_island_specifics(full_plan):
    full_plan.template_code = "RI"
    full_plan.save()
    html = pdf.render_plan_html(full_plan)
    assert "Imminent failure" in html  # Appendix G labels
    assert "Level 2: RIEMA" in html  # Appendix H contact checklist
    assert "Rhode Island Emergency Management Agency" in html  # annual review approvals (Appendix M)
    assert "2.5.2 Dam Owner/Operator" in html  # numbered responsibilities
    assert "Level 3: Unusual incident" not in html


def test_wisconsin_concurrence_and_level_order(full_plan):
    html = pdf.render_plan_html(full_plan)
    assert "1. State Dam Safety Engineer, DNR" in html
    assert html.index("Level 1: Failure imminent or has happened") < html.index("Level 3: Unusual incident")
    assert "Critical facility (Y/N)" in html
    assert "DAM FAILURE SHADOW MAP (LAST PAGE)" in html
