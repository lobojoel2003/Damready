"""Render a call-down flowchart as SVG.

The same SVG is used on screen (preview) and in the PDFs, so what the owner
builds is exactly what prints. The layout is a top-down tidy tree: a start
box for the person who spots the problem, then each contact below whoever
calls them, siblings numbered in calling order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from damready.plans.models import ContactCategory, EmergencyActionPlan

BOX_W = 224
BOX_H = 78
GAP_X = 22
GAP_Y = 44
MARGIN = 16
START_H = 58
STACK_MIN = 4  # stack leaf children vertically when there are at least this many
STACK_INDENT = 34
STACK_GAP = 14

CATEGORY_ACCENT = {
    ContactCategory.EMERGENCY_911: "#c8102e",
    ContactCategory.LOCAL_EMA: "#c8102e",
    ContactCategory.STATE_EMA: "#c8102e",
    ContactCategory.LAW_ENFORCEMENT: "#c8102e",
    ContactCategory.STATE_DAM_SAFETY: "#1f5fa8",
    ContactCategory.NWS: "#1f5fa8",
    ContactCategory.ENGINEER: "#1f5fa8",
    ContactCategory.OWNER: "#13294b",
    ContactCategory.OPERATOR: "#13294b",
    ContactCategory.DOWNSTREAM: "#6b4e16",
    ContactCategory.UTILITY: "#6b4e16",
}


@dataclass
class Box:
    title: str
    lines: list[str]
    phone: str
    accent: str
    order: int | None = None
    alt_phone: str = ""
    children: list[Box] = field(default_factory=list)
    x: float = 0.0
    y: float = 0.0
    width: float = 0.0  # width of this subtree

    @property
    def stacked(self) -> bool:
        """Many people called by one person print as a vertical list, to keep the chart narrow."""
        return len(self.children) >= STACK_MIN and all(not c.children for c in self.children)


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _boxes(items: list[dict]) -> list[Box]:
    boxes = []
    for order, item in enumerate(items, start=1):
        contact = item["contact"]
        lines = [line for line in (contact.title, contact.agency) if line]
        if item["node"].note:
            lines.append(item["node"].note)
        boxes.append(
            Box(
                title=contact.name,
                lines=lines[:2],
                phone=contact.phone_primary,
                alt_phone=contact.phone_secondary,
                accent=CATEGORY_ACCENT.get(contact.category, "#4a5568"),
                order=order,
                children=_boxes(item["children"]),
            )
        )
    return boxes


def _measure(box: Box) -> float:
    if not box.children:
        box.width = BOX_W
    elif box.stacked:
        for child in box.children:
            child.width = BOX_W
        box.width = BOX_W + STACK_INDENT
    else:
        total = sum(_measure(child) for child in box.children) + GAP_X * (len(box.children) - 1)
        box.width = max(BOX_W, total)
    return box.width


def _place(box: Box, left: float, top: float) -> None:
    box.x = left + box.width / 2 - BOX_W / 2
    box.y = top
    if box.stacked:
        box.x = left
        for i, child in enumerate(box.children):
            child.x = left + STACK_INDENT
            child.y = top + BOX_H + GAP_Y / 2 + i * (BOX_H + STACK_GAP)
        return
    if box.children:
        children_width = sum(c.width for c in box.children) + GAP_X * (len(box.children) - 1)
        cursor = left + (box.width - children_width) / 2
        for child in box.children:
            _place(child, cursor, top + BOX_H + GAP_Y)
            cursor += child.width + GAP_X


def _all(box: Box):
    yield box
    for child in box.children:
        yield from _all(child)


def _connector(x1: float, y1: float, x2: float, y2: float) -> str:
    mid = y1 + (y2 - y1) / 2
    return (
        f'<path d="M{x1:.1f},{y1:.1f} V{mid:.1f} H{x2:.1f} V{y2 - 6:.1f}" fill="none" '
        f'stroke="#334155" stroke-width="1.6"/>'
        f'<path d="M{x2 - 5:.1f},{y2 - 8:.1f} L{x2:.1f},{y2:.1f} L{x2 + 5:.1f},{y2 - 8:.1f}" fill="#334155"/>'
    )


def render_tree_svg(roots: list[Box], *, level_name: str, level_color: str, start_label: str) -> str:
    start = Box(title=start_label, lines=[level_name], phone="", accent=level_color, children=roots)
    _measure(start)
    _place(start, MARGIN, MARGIN)
    boxes = list(_all(start))
    width = start.width + MARGIN * 2
    height = max(b.y for b in boxes) + BOX_H + MARGIN
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
        f'width="{width:.0f}" height="{height:.0f}" font-family="DejaVu Sans, Helvetica, Arial, sans-serif" '
        f'role="img" aria-label="Notification flowchart, {escape(level_name)}">'
    ]
    for box in boxes:
        box_h = START_H if box is start else BOX_H
        if box.stacked:
            spine_x = box.x + STACK_INDENT / 2
            last_mid = box.children[-1].y + BOX_H / 2
            parts.append(
                f'<path d="M{spine_x:.1f},{box.y + box_h:.1f} V{last_mid:.1f}" fill="none" stroke="#334155" '
                f'stroke-width="1.6"/>'
            )
            for child in box.children:
                mid = child.y + BOX_H / 2
                parts.append(
                    f'<path d="M{spine_x:.1f},{mid:.1f} H{child.x - 6:.1f}" fill="none" stroke="#334155" '
                    f'stroke-width="1.6"/><path d="M{child.x - 8:.1f},{mid - 5:.1f} L{child.x:.1f},{mid:.1f} '
                    f'L{child.x - 8:.1f},{mid + 5:.1f}" fill="#334155"/>'
                )
            continue
        for child in box.children:
            parts.append(_connector(box.x + BOX_W / 2, box.y + box_h, child.x + BOX_W / 2, child.y))
    for box in boxes:
        if box is start:
            parts.append(
                f'<rect x="{box.x:.1f}" y="{box.y:.1f}" width="{BOX_W}" height="{START_H}" rx="10" '
                f'fill="{level_color}"/>'
                f'<text x="{box.x + BOX_W / 2:.1f}" y="{box.y + 24:.1f}" text-anchor="middle" fill="#fff" '
                f'font-size="13" font-weight="700">{escape(_clip(box.title, 28))}</text>'
                f'<text x="{box.x + BOX_W / 2:.1f}" y="{box.y + 43:.1f}" text-anchor="middle" fill="#fff" '
                f'font-size="10.5">{escape(_clip(level_name, 34))}</text>'
            )
            continue
        parts.append(
            f'<rect x="{box.x:.1f}" y="{box.y:.1f}" width="{BOX_W}" height="{BOX_H}" rx="7" fill="#ffffff" '
            f'stroke="#334155" stroke-width="1.3"/>'
            f'<rect x="{box.x:.1f}" y="{box.y:.1f}" width="7" height="{BOX_H}" rx="3" fill="{box.accent}"/>'
            f'<text x="{box.x + 16:.1f}" y="{box.y + 19:.1f}" font-size="12" font-weight="700" fill="#0f172a">'
            f"{escape(_clip(box.title, 24))}</text>"
        )
        for i, line in enumerate(box.lines):
            parts.append(
                f'<text x="{box.x + 16:.1f}" y="{box.y + 35 + i * 13:.1f}" font-size="9.5" fill="#475569">'
                f"{escape(_clip(line, 34))}</text>"
            )
        alt = (
            f'<tspan font-size="9" font-weight="400" fill="#475569"> alt {escape(_clip(box.alt_phone, 18))}</tspan>'
            if box.alt_phone
            else ""
        )
        parts.append(
            f'<text x="{box.x + 16:.1f}" y="{box.y + BOX_H - 10:.1f}" font-size="12" font-weight="700" '
            f'fill="#0f172a">{escape(_clip(box.phone, 20))}{alt}</text>'
        )
        if box.order is not None:
            cx, cy = box.x + BOX_W - 14, box.y + 14
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="{level_color}"/>'
                f'<text x="{cx:.1f}" y="{cy + 3.6:.1f}" text-anchor="middle" font-size="10" font-weight="700" '
                f'fill="#fff">{box.order}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def flowchart_svg(plan: EmergencyActionPlan, level_code: str) -> str:
    level = plan.template.level(level_code)
    if level is None:
        raise ValueError(f"Unknown level {level_code}")
    roots = _boxes(plan.call_tree(level_code))
    return render_tree_svg(
        roots, level_name=level.name, level_color=level.color, start_label="Event detected by observer"
    )


def flatten_call_order(plan: EmergencyActionPlan, level_code: str) -> list[dict]:
    """Depth-first call list for the field card: who calls whom, in order."""
    rows: list[dict] = []

    def walk(items: list[dict], depth: int, caller: str) -> None:
        for order, item in enumerate(items, start=1):
            contact = item["contact"]
            limit = max(10, 24 - 3 * depth)
            label = contact.name if len(contact.name) <= limit else contact.name[: limit - 1].rstrip() + "…"
            rows.append(
                {"contact": contact, "label": label, "depth": depth, "order": order, "caller": caller,
                 "note": item["node"].note}
            )  # fmt: skip
            walk(item["children"], depth + 1, contact.name)

    walk(plan.call_tree(level_code), 0, "Observer")
    return rows
