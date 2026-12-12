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


def test_state_templates_extend_fema():
    wi, ri = st.get_template("WI"), st.get_template("RI")
    assert wi.agency_name == "Wisconsin Department of Natural Resources (DNR)"
    assert wi.regulation == "Wis. Admin. Code ch. NR 333"
    assert ri.regulation.startswith("R.I. Gen. Laws ch. 46-19")
    assert {wi.review_status, ri.review_status} == {"verified"}
    # inherited from the FEMA base
    assert wi.glossary == st.get_template("FEMA").glossary
    assert ri.preventive_actions == st.get_template("FEMA").preventive_actions


def test_wisconsin_numbers_levels_most_severe_first():
    """In Wisconsin's template Level 1 is a dam failure: the reverse of FEMA's numbering."""
    wi = st.get_template("WI")
    assert [(lv.short, lv.code) for lv in wi.levels] == [
        ("Level 1", "imminent"),
        ("Level 2", "potential"),
        ("Level 3", "nonfailure"),
    ]
    assert wi.level("imminent").name == "Level 1: Failure imminent or has happened"
    assert wi.level("nonfailure").name == "Level 3: Unusual incident"
    assert wi.most_severe.short == "Level 1"
    assert [lv.code for lv in wi.levels_by_severity] == ["nonfailure", "potential", "imminent"]


def test_rhode_island_levels_follow_its_template():
    ri = st.get_template("RI")
    assert [lv.name for lv in ri.levels] == [
        "Level 1: Non-emergency, unusual event, slowly developing",
        "Level 2: Potential dam failure situation, rapidly developing",
        "Level 3: Urgent; dam failure is in progress or appears to be imminent",
    ]
    assert [lv.label for lv in ri.levels] == ["Non-failure", "Potential failure", "Imminent failure"]


def test_wisconsin_sections_follow_the_dnr_template():
    headings = [s.heading for s in st.get_template("WI").sections if s.number or s.title.startswith("APPENDIX")]
    assert headings == [
        "I. LOCATION MAP", "II. CONCURRENCE", "III. PURPOSE AND INTENT", "IV. DESCRIPTION OF DAM",
        "V. POTENTIAL IMPACTS", "A. NEARBY DAMS", "B. HYDRAULIC SHADOW MAP", "C. AFFECTED PROPERTIES/INFRASTRUCTURE",
        "D. CRITICAL FACILITIES", "VI. EMERGENCY LEVEL", "D. NOTIFICATION LISTS AND FLOWCHARTS",
        "VII. DURING THE INCIDENT", "A. ACCESS POINTS", "B. AVAILABLE RESOURCES", "VIII. AFTER THE INCIDENT",
        "A. REENTRY AND RECOVERY", "B. AFTER ACTION REVIEW", "IX. UPDATING THE EAP", "A. OWNER REVIEW AND UPDATES",
        "B. EMERGENCY MANAGEMENT REVIEW AND UPDATES", "APPENDIX A: GLOSSARY OF TERMS",
        "APPENDIX B: AFFECTED PROPERTIES/INFRASTRUCTURE CONTACT INFORMATION",
        "APPENDIX C: NOTIFICATION LISTS AND FLOWCHARTS", "APPENDIX D: COMMUNICATION DOCUMENTATION CHART",
        "APPENDIX E: AVAILABLE RESOURCES", "APPENDIX F: LIST OF EAP HOLDERS", "APPENDIX G: EAP UPDATE CHART",
    ]  # fmt: skip
    assert st.get_template("WI").sections[-1].title == "DAM FAILURE SHADOW MAP (LAST PAGE)"


def test_rhode_island_sections_follow_the_riema_template():
    sections = st.get_template("RI").sections
    top = [s.heading for s in sections if s.number.startswith("Section")]
    assert top == [
        "Section 1: Introduction", "Section 2: Planning", "Section 3: Preparedness", "Section 4: Response",
        "Section 5: Plan Maintenance", "Section 6: Acronyms and Glossary", "Section 7: References",
    ]  # fmt: skip
    appendices = [s.title.split(":")[0] for s in sections if s.title.startswith("Appendix")]
    assert appendices == [f"Appendix {letter}" for letter in "ABCDEFGHIJKLMNO"]
    assert [s.title for s in sections[:4]] == [
        "Emergency Action Plan",
        "Emergency Action Plan Distribution",
        "Table of Contents",
        "Executive Summary",
    ]


def test_guidance_tables_match_the_official_templates():
    def level_for(code: str, event: str, prefix: str) -> str:
        rows = st.get_template(code).guidance_rows()
        return next(r["level"].label for r in rows if r["event"] == event and r["text"].startswith(prefix))

    assert level_for("WI", "Embankment overtopping", "Water from the impoundment is flowing") == "Level 1"
    assert level_for("WI", "Seepage", "New seepage areas on or near the dam") == "Level 3"
    assert level_for("WI", "Cracking of embankment or other structural component", "New cracks") == "Level 3"
    assert level_for("WI", "Instruments", "Instrumentation readings") == "Level 3"
    assert level_for("RI", "Embankment movement", "Visual movement/slippage") == "Non-failure"
    assert level_for("RI", "Earthquake", "Earthquake resulted in uncontrolled") == "Imminent failure"


def test_state_upkeep_rules():
    for code in ("WI", "RI"):
        template = st.get_template(code)
        assert template.contact_verification_months == 12
        assert [(e["kind"], e["every_years"]) for e in template.exercises] == [("tabletop", 5)]
    assert [e["kind"] for e in st.get_template("FEMA").exercises] == ["drill", "tabletop"]


def test_agency_contacts_and_signatories():
    wi, ri = st.get_template("WI"), st.get_template("RI")
    assert ("DNR Duty Officer", "(608) 576-5358") in [(a["name"], a["phone"]) for a in wi.agency_contacts]
    assert ("RIEMA 24 Hour Hotline", "(401) 946-9996") in [(a["name"], a["phone"]) for a in ri.agency_contacts]
    assert [s["party"] for s in wi.signatories if s["required"]][:3] == [
        "State Dam Safety Engineer, DNR",
        "Dam Owner",
        "Dam Operator",
    ]
    assert st.get_template("FEMA").agency_contacts == []


def test_agency_placeholder_in_responsibilities():
    fema = st.get_template("FEMA")
    parties = [r["party"] for r in fema.responsibilities]
    assert fema.agency_name in parties
    assert not any("{agency}" in p for p in parties)


def test_guidance_rows_group_events():
    template = st.get_template("FEMA")
    rows = template.guidance_rows()
    overtopping = [r for r in rows if r["event"] == "Embankment overtopping"]
    assert [r["first"] for r in overtopping] == [True, False]
    assert overtopping[0]["span"] == 2
    assert overtopping[1]["level"].code == "imminent"
    assert template.signs_for("imminent")[0].startswith("Embankment overtopping:")


def test_forms_are_complete():
    for template in st.all_templates().values():
        for section in template.sections:
            if section.block == "form":
                form = template.form(section.options["form"])
                assert form["columns"], section.id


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
        (lambda d: d["conditions"][0]["situations"].append({"level": "high_flow", "text": "?"}), "unknown level"),
        (lambda d: d["requirements"]["exercises"].append({"kind": "party", "every_years": 1}), "exercise kind"),
        (lambda d: d["requirements"]["exercises"].append({"kind": "drill", "every_years": 0}), "at least 1"),
        (lambda d: d.update(review_status="maybe"), "review_status"),
        (lambda d: d.update(sections=[s for s in d["sections"] if s["block"] != "flowcharts"]), "flowcharts"),
        (lambda d: d["call_trees"].update(level9=[]), "call_trees"),
        (lambda d: d["levels"][0].update(code="severe"), "must be one of"),
        (lambda d: d.update(levels=[lv for lv in d["levels"] if lv["code"] != "imminent"]), "imminent"),
        (lambda d: d["sections"].append({"id": "f", "title": "F", "block": "form", "options": {"form": "x"}}), "form"),
        (lambda d: d.update(agency_contacts=[{"name": "X"}]), "name and a phone"),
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
    assert all(not s.heading_only for s in st.get_template("RI").text_sections)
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
