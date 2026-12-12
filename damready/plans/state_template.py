"""State EAP templates, stored as YAML data files.

Each file in ``state_templates/`` describes one jurisdiction's EAP format:
emergency level names, the ordered sections of the plan (each rendered by a
named *block*), the guidance table for deciding the emergency level, default
responsibilities and actions, starter call-down trees, fill-in forms,
the state's own emergency numbers and the upkeep rules (contact verification
interval, exercise frequency). A state file can ``extends: FEMA`` and
override only the keys that differ. Adding a state needs no code: drop a YAML
file in the folder and run the tests, which validate every file.

Emergency levels are identified by *severity* codes (``nonfailure``,
``potential``, ``imminent``), never by their number. States number their
levels differently: in Wisconsin "Level 1" is a dam failure, in Rhode Island
it is an unusual event. Plans store severity codes, so switching a plan's
template can never turn a non-failure flowchart into a failure flowchart.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

TEMPLATE_DIR = Path(__file__).resolve().parent / "state_templates"

BLOCKS = {
    "cover", "signatures", "toc", "flowcharts", "text", "dam_description", "responsibilities",
    "detection", "notification", "actions", "termination", "inundation", "at_risk", "maintenance",
    "contacts", "plan_holders", "records", "revisions", "form", "glossary", "location_map",
    "preventive_actions",
}  # fmt: skip
# Severity of each level code: higher is more severe.
SEVERITY = {"high_flow": 0, "nonfailure": 1, "potential": 2, "imminent": 3}
REQUIRED_KEYS = {"code", "name", "title", "agency", "levels", "sections", "requirements", "conditions"}
EXERCISE_KINDS = {"orientation", "drill", "tabletop", "functional", "full_scale"}
REVIEW_STATUSES = {"guidance", "verified", "unverified"}
CONTACT_CATEGORIES = {
    "owner", "operator", "engineer", "emergency_911", "local_ema", "state_ema", "state_dam_safety", "nws",
    "law_enforcement", "downstream", "utility", "contractor", "other",
}  # fmt: skip


class TemplateError(ValueError):
    pass


@dataclass(frozen=True)
class Level:
    code: str
    name: str
    short: str
    color: str
    summary: str
    description: str
    default_actions: tuple[str, ...]
    guidance_label: str = ""

    @property
    def label(self) -> str:
        """How the guidance table names this level (e.g. "Level 2" or "Potential failure")."""
        return self.guidance_label or self.short

    @property
    def severity(self) -> int:
        return SEVERITY[self.code]

    @property
    def is_most_severe(self) -> bool:
        return self.code == "imminent"


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    block: str
    number: str = ""
    default: str = ""
    subsection: bool = False
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def heading(self) -> str:
        return f"{self.number} {self.title}" if self.number else self.title

    @property
    def heading_only(self) -> bool:
        return bool(self.options.get("heading_only"))

    def option(self, name: str, default: Any = None) -> Any:
        return self.options.get(name, default)


@dataclass(frozen=True)
class StateTemplate:
    code: str
    data: dict[str, Any]

    # -- identity ------------------------------------------------------------
    @property
    def name(self) -> str:
        return self.data["name"]

    @property
    def state(self) -> str:
        return self.data.get("state", "")

    @property
    def title(self) -> str:
        return self.data["title"]

    @property
    def agency_name(self) -> str:
        return self.data["agency"]["name"]

    @property
    def agency_short(self) -> str:
        return self.data["agency"].get("short", self.agency_name)

    @property
    def regulation(self) -> str:
        return self.data.get("regulation", "")

    @property
    def source(self) -> dict[str, str]:
        return self.data.get("source", {})

    @property
    def review_status(self) -> str:
        return self.data.get("review_status", "unverified")

    @property
    def review_note(self) -> str:
        return self.data.get("review_note", "")

    @property
    def state_id_label(self) -> str:
        return self.data.get("state_id_label", "State dam ID")

    # -- upkeep rules ----------------------------------------------------------
    @property
    def requirements(self) -> dict[str, Any]:
        return self.data["requirements"]

    @property
    def contact_verification_months(self) -> int:
        return int(self.requirements.get("contact_verification_months", 12))

    @property
    def exercises(self) -> list[dict[str, Any]]:
        return list(self.requirements.get("exercises", []))

    # -- emergency levels ------------------------------------------------------
    @property
    def levels(self) -> list[Level]:
        """Levels in the order the state lists them (which may be most severe first)."""
        return [
            Level(
                code=lv["code"],
                name=lv["name"],
                short=lv.get("short", lv["code"]),
                color=lv.get("color", "#555555"),
                summary=lv.get("summary", ""),
                description=lv.get("description", ""),
                default_actions=tuple(lv.get("default_actions", [])),
                guidance_label=lv.get("guidance_label", ""),
            )
            for lv in self.data["levels"]
        ]

    def level(self, code: str) -> Level | None:
        return next((lv for lv in self.levels if lv.code == code), None)

    @property
    def level_codes(self) -> list[str]:
        return [lv.code for lv in self.levels]

    @property
    def levels_by_severity(self) -> list[Level]:
        """Least severe first."""
        return sorted(self.levels, key=lambda lv: lv.severity)

    @property
    def most_severe(self) -> Level:
        return self.levels_by_severity[-1]

    # -- sections --------------------------------------------------------------
    @property
    def sections(self) -> list[Section]:
        return [
            Section(
                id=s["id"],
                title=s["title"],
                block=s["block"],
                number=str(s.get("number", "")),
                default=s.get("default", ""),
                subsection=bool(s.get("subsection", False)),
                options=dict(s.get("options") or {}),
            )
            for s in self.data["sections"]
        ]

    def section(self, section_id: str) -> Section | None:
        return next((s for s in self.sections if s.id == section_id), None)

    def section_for_block(self, block: str) -> Section | None:
        return next((s for s in self.sections if s.block == block), None)

    @property
    def text_sections(self) -> list[Section]:
        """Sections whose text the owner can edit."""
        return [s for s in self.sections if s.block == "text" and not s.heading_only]

    # -- guidance for deciding the emergency level ---------------------------
    @property
    def conditions(self) -> list[dict[str, Any]]:
        return self.data["conditions"]

    def guidance_rows(self) -> list[dict[str, Any]]:
        """The guidance table as the states print it: event, situation, level."""
        rows = []
        for cond in self.conditions:
            for index, situation in enumerate(cond["situations"]):
                rows.append(
                    {
                        "event": cond["event"],
                        "first": index == 0,
                        "span": len(cond["situations"]),
                        "text": situation["text"],
                        "level": self.level(situation["level"]),
                    }
                )
        return rows

    def signs_for(self, level_code: str) -> list[str]:
        return [
            f"{cond['event']}: {s['text']}"
            for cond in self.conditions
            for s in cond["situations"]
            if s["level"] == level_code
        ]

    # -- people and numbers ----------------------------------------------------
    @property
    def responsibilities(self) -> list[dict[str, Any]]:
        out = []
        for item in self.data.get("responsibilities", []):
            item = dict(item)
            item["party"] = item["party"].replace("{agency}", self.agency_name)
            out.append(item)
        return out

    @property
    def signatories(self) -> list[dict[str, Any]]:
        """Who signs the approval or concurrence page."""
        if self.data.get("signatories"):
            return [dict(s) for s in self.data["signatories"]]
        return [{"party": r["party"], "required": True} for r in self.responsibilities]

    @property
    def agency_contacts(self) -> list[dict[str, Any]]:
        """Emergency numbers printed in the state's official template."""
        return [dict(c) for c in self.data.get("agency_contacts", [])]

    @property
    def holders_default(self) -> list[str]:
        return list(self.data.get("holders_default", []))

    # -- other content ---------------------------------------------------------
    @property
    def termination_default(self) -> str:
        return self.data.get("termination", {}).get("default", "")

    @property
    def response_steps(self) -> list[dict[str, str]]:
        return list(self.data.get("response_steps", []))

    @property
    def glossary(self) -> list[dict[str, str]]:
        return list(self.data.get("glossary", []))

    @property
    def acronyms(self) -> list[dict[str, str]]:
        return list(self.data.get("acronyms", []))

    @property
    def preventive_actions(self) -> list[dict[str, Any]]:
        return list(self.data.get("preventive_actions", []))

    def form(self, form_id: str) -> dict[str, Any]:
        return dict(self.data.get("forms", {}).get(form_id, {}))

    def call_tree(self, level_code: str) -> list[dict[str, Any]]:
        return copy.deepcopy(self.data.get("call_trees", {}).get(level_code, []))


def _deep_merge(base: dict, override: dict) -> dict:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _read_raw() -> dict[str, dict[str, Any]]:
    raw = {}
    for path in sorted(TEMPLATE_DIR.glob("*.yaml")):
        with path.open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        code = str(data.get("code", "")).upper()
        if not code:
            raise TemplateError(f"{path.name}: missing 'code'")
        if code in raw:
            raise TemplateError(f"{path.name}: duplicate template code {code}")
        data["code"] = code
        data["_file"] = path.name
        raw[code] = data
    return raw


def _resolve(code: str, raw: dict[str, dict[str, Any]], seen: tuple[str, ...] = ()) -> dict[str, Any]:
    if code in seen:
        raise TemplateError(f"Template inheritance loop: {' -> '.join((*seen, code))}")
    data = raw[code]
    parent = data.get("extends")
    if not parent:
        return copy.deepcopy(data)
    parent = str(parent).upper()
    if parent not in raw:
        raise TemplateError(f"{data['_file']}: extends unknown template {parent}")
    child = {k: v for k, v in data.items() if k != "extends"}
    return _deep_merge(_resolve(parent, raw, (*seen, code)), child)


def validate(data: dict[str, Any]) -> list[str]:
    """Return a list of problems with a resolved template (empty when valid)."""
    name = data.get("_file", data.get("code", "?"))
    problems = [f"{name}: missing key '{key}'" for key in sorted(REQUIRED_KEYS - data.keys())]
    if problems:
        return problems
    if data.get("review_status", "unverified") not in REVIEW_STATUSES:
        problems.append(f"{name}: review_status must be one of {sorted(REVIEW_STATUSES)}")
    if not isinstance(data["agency"], dict) or not data["agency"].get("name"):
        problems.append(f"{name}: agency.name is required")
    levels = data["levels"]
    codes = [lv.get("code") for lv in levels]
    if not levels or len(codes) != len(set(codes)) or not all(codes):
        problems.append(f"{name}: levels need unique, non-empty codes")
    for lv in levels:
        if lv.get("code") not in SEVERITY:
            problems.append(f"{name}: level code {lv.get('code')!r} must be one of {sorted(SEVERITY)}")
        if not lv.get("name"):
            problems.append(f"{name}: level {lv.get('code')} has no name")
    if "imminent" not in codes:
        problems.append(f"{name}: a template needs an 'imminent' (dam failure) level")
    section_ids = [s.get("id") for s in data["sections"]]
    if len(section_ids) != len(set(section_ids)):
        problems.append(f"{name}: duplicate section ids")
    forms = data.get("forms", {})
    for section in data["sections"]:
        if section.get("block") not in BLOCKS:
            problems.append(f"{name}: section {section.get('id')} uses unknown block {section.get('block')!r}")
        if not section.get("title"):
            problems.append(f"{name}: section {section.get('id')} has no title")
        if section.get("block") == "form":
            form_id = (section.get("options") or {}).get("form")
            form = forms.get(form_id)
            if not form or not form.get("columns"):
                problems.append(f"{name}: section {section.get('id')} needs options.form naming a form with columns")
    if "flowcharts" not in {s.get("block") for s in data["sections"]}:
        problems.append(f"{name}: a plan must include a 'flowcharts' section")
    for cond in data["conditions"]:
        for situation in cond.get("situations", []):
            if situation.get("level") not in codes:
                problems.append(f"{name}: condition {cond.get('event')!r} refers to unknown level")
    for level_code in data.get("call_trees", {}):
        if level_code not in codes:
            problems.append(f"{name}: call_trees has unknown level {level_code}")
    for exercise in data["requirements"].get("exercises", []):
        if exercise.get("kind") not in EXERCISE_KINDS:
            problems.append(f"{name}: unknown exercise kind {exercise.get('kind')!r}")
        if int(exercise.get("every_years", 0)) < 1:
            problems.append(f"{name}: exercise every_years must be at least 1")
    for contact in data.get("agency_contacts", []):
        if not contact.get("name") or not contact.get("phone"):
            problems.append(f"{name}: agency_contacts entries need a name and a phone")
        if contact.get("category", "other") not in CONTACT_CATEGORIES:
            problems.append(f"{name}: agency contact {contact.get('name')!r} has unknown category")
    return problems


@cache
def all_templates() -> dict[str, StateTemplate]:
    raw = _read_raw()
    resolved = {}
    for code in raw:
        data = _resolve(code, raw)
        problems = validate(data)
        if problems:
            raise TemplateError("; ".join(problems))
        resolved[code] = StateTemplate(code=code, data=data)
    return resolved


def get_template(code: str) -> StateTemplate:
    templates = all_templates()
    return templates.get((code or "").upper()) or templates["FEMA"]


def template_choices() -> list[tuple[str, str]]:
    templates = sorted(all_templates().values(), key=lambda t: (t.code != "FEMA", t.name))
    return [(t.code, t.name) for t in templates]


def template_for_state(state: str) -> StateTemplate:
    for template in all_templates().values():
        if template.state and template.state == (state or "").upper():
            return template
    return all_templates()["FEMA"]
