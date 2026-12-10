import copy

import pytest

from damready.plans import state_template as st


def test_all_templates_load_and_validate():
    templates = st.all_templates()
    assert {"FEMA", "WI", "RI"} <= set(templates)
    for template in templates.values():
        assert st.validate(template.data) == []
        assert template.levels, template.code
        assert any(s.block == "flowcharts" for s in template.sections)


def test_state_template_extends_fema():
    wi = st.get_template("WI")
    fema = st.get_template("FEMA")
    assert wi.agency_name.startswith("Wisconsin Department of Natural Resources")
    assert wi.regulation == "Wis. Admin. Code ch. NR 333"
    assert wi.level_codes == fema.level_codes
    assert [s.id for s in wi.sections] == [s.id for s in fema.sections]
    assert wi.review_status == "unverified"


def test_agency_placeholder_in_responsibilities():
    ri = st.get_template("RI")
    parties = [r["party"] for r in ri.responsibilities]
    assert ri.agency_name in parties
    assert not any("{agency}" in p for p in parties)


def test_condition_rows_have_one_cell_per_level():
    template = st.get_template("FEMA")
    rows = template.condition_rows()
    assert rows
    assert all(len(r["cells"]) == len(template.levels) for r in rows)
    overtopping = next(r for r in rows if r["event"] == "Embankment overtopping")
    assert overtopping["cells"][0] == ""  # no Level 1 situation
    assert "flowing over" in overtopping["cells"][2]


def test_unknown_code_falls_back_to_fema():
    assert st.get_template("ZZ").code == "FEMA"
    assert st.get_template("").code == "FEMA"


def test_template_for_state():
    assert st.template_for_state("wi").code == "WI"
    assert st.template_for_state("RI").code == "RI"
    assert st.template_for_state("TX").code == "FEMA"


def test_choices_put_generic_first():
    choices = st.template_choices()
    assert choices[0][0] == "FEMA"
    assert ("WI", "Wisconsin (DNR)") in choices


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d.pop("levels"), "missing key 'levels'"),
        (lambda d: d["sections"].append({"id": "x", "title": "X", "block": "nope"}), "unknown block"),
        (lambda d: d["sections"].append(dict(d["sections"][0])), "duplicate section ids"),
        (lambda d: d["levels"].append(dict(d["levels"][0])), "unique"),
        (lambda d: d["conditions"][0]["situations"].append({"level": "L9", "text": "?"}), "unknown level"),
        (lambda d: d["requirements"]["exercises"].append({"kind": "party", "every_years": 1}), "exercise kind"),
        (lambda d: d["requirements"]["exercises"].append({"kind": "drill", "every_years": 0}), "at least 1"),
        (lambda d: d.update(review_status="maybe"), "review_status"),
        (lambda d: d.update(sections=[s for s in d["sections"] if s["block"] != "flowcharts"]), "flowcharts"),
        (lambda d: d["call_trees"].update(L9=[]), "call_trees"),
    ],
)
def test_validate_reports_problems(mutate, message):
    data = copy.deepcopy(st.get_template("FEMA").data)
    mutate(data)
    problems = st.validate(data)
    assert any(message in p for p in problems), problems


def test_text_sections_have_defaults():
    template = st.get_template("FEMA")
    assert {s.id for s in template.text_sections} == {"purpose", "resources"}
    assert all(s.default for s in template.text_sections)


def test_section_heading_includes_number():
    section = st.get_template("FEMA").section("purpose")
    assert section.heading == "2. Statement of purpose"
    assert st.get_template("FEMA").section("contacts").heading == "Appendix A: Contact directory"


def test_inheritance_loop_is_detected(monkeypatch):
    raw = {
        "A": {"code": "A", "extends": "B", "_file": "a.yaml"},
        "B": {"code": "B", "extends": "A", "_file": "b.yaml"},
    }
    with pytest.raises(st.TemplateError, match="loop"):
        st._resolve("A", raw)


def test_unknown_parent_is_reported():
    raw = {"A": {"code": "A", "extends": "NOPE", "_file": "a.yaml"}}
    with pytest.raises(st.TemplateError, match="unknown template"):
        st._resolve("A", raw)
