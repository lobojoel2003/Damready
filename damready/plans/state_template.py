"""State EAP templates, stored as YAML data files.

Each file in ``state_templates/`` describes one jurisdiction's EAP format:
emergency level names, the ordered sections of the plan (each rendered by a
named *block*), the detection table, default responsibilities and actions,
starter call-down trees and the upkeep rules (contact verification interval,
exercise frequency). A state file can ``extends: FEMA`` and override only the
keys that differ. Adding a state needs no code: drop a YAML file in the
folder and run the tests, which validate every file.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import yaml

TEMPLATE_DIR = Path(__file__).resolve().parent / "state_templates"

BLOCKS = {
    "cover", "signatures", "toc", "flowcharts", "text", "dam_description", "responsibilities",
    "detection", "notification", "actions", "termination", "inundation", "maintenance",
    "contacts", "plan_holders", "records", "revisions",
}  # fmt: skip
REQUIRED_KEYS = {"code", "name", "title", "agency", "levels", "sections", "requirements", "conditions"}
EXERCISE_KINDS = {"orientation", "drill", "tabletop", "functional", "full_scale"}
REVIEW_STATUSES = {"guidance", "verified", "unverified"}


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


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    block: str
    number: str = ""
    default: str = ""

    @property
    def heading(self) -> str:
        return f"{self.number}. {self.title}" if self.number else self.title


@dataclass(frozen=True)
class StateTemplate:
    code: str
    data: dict[str, Any]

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
    def requirements(self) -> dict[str, Any]:
        return self.data["requirements"]

    @property
    def contact_verification_months(self) -> int:
        return int(self.requirements.get("contact_verification_months", 12))

    @property
    def exercises(self) -> list[dict[str, Any]]:
        return list(self.requirements.get("exercises", []))

    @property
    def levels(self) -> list[Level]:
        return [
            Level(
                code=lv["code"],
                name=lv["name"],
                short=lv.get("short", lv["code"]),
                color=lv.get("color", "#555555"),
                summary=lv.get("summary", ""),
                description=lv.get("description", ""),
                default_actions=tuple(lv.get("default_actions", [])),
            )
            for lv in self.data["levels"]
        ]

    def level(self, code: str) -> Level | None:
        return next((lv for lv in self.levels if lv.code == code), None)

    @property
    def level_codes(self) -> list[str]:
        return [lv.code for lv in self.levels]

    @property
    def sections(self) -> list[Section]:
        return [
            Section(
                id=s["id"],
                title=s["title"],
                block=s["block"],
                number=str(s.get("number", "")),
                default=s.get("default", ""),
            )
            for s in self.data["sections"]
        ]

    def section(self, section_id: str) -> Section | None:
        return next((s for s in self.sections if s.id == section_id), None)

    @property
    def text_sections(self) -> list[Section]:
        return [s for s in self.sections if s.block == "text"]

    @property
    def conditions(self) -> list[dict[str, Any]]:
        return self.data["conditions"]

    def condition_rows(self) -> list[dict[str, Any]]:
        """Detection table as rows with one cell per level (blank where none)."""
        rows = []
        for cond in self.conditions:
            cells = {s["level"]: s["text"] for s in cond["situations"]}
            rows.append({"event": cond["event"], "cells": [cells.get(code, "") for code in self.level_codes]})
        return rows

    @property
    def responsibilities(self) -> list[dict[str, Any]]:
        out = []
        for item in self.data.get("responsibilities", []):
            item = dict(item)
            item["party"] = item["party"].replace("{agency}", self.agency_name)
            out.append(item)
        return out

    @property
    def termination_default(self) -> str:
        return self.data.get("termination", {}).get("default", "")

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
        if not lv.get("name"):
            problems.append(f"{name}: level {lv.get('code')} has no name")
    section_ids = [s.get("id") for s in data["sections"]]
    if len(section_ids) != len(set(section_ids)):
        problems.append(f"{name}: duplicate section ids")
    for section in data["sections"]:
        if section.get("block") not in BLOCKS:
            problems.append(f"{name}: section {section.get('id')} uses unknown block {section.get('block')!r}")
        if not section.get("title"):
            problems.append(f"{name}: section {section.get('id')} has no title")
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
