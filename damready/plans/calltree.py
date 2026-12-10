"""Load, save and seed the call-down flowcharts."""

from __future__ import annotations

from typing import Any

from django.db import transaction

from damready.plans.models import CallTreeNode, Contact, ContactCategory, EmergencyActionPlan

MAX_DEPTH = 8
MAX_NODES = 60
# Categories where every matching contact is added, not just the first one.
FAN_OUT_CATEGORIES = {ContactCategory.DOWNSTREAM, ContactCategory.UTILITY}


class TreeError(ValueError):
    pass


def contact_payload(contact: Contact) -> dict[str, Any]:
    return {
        "id": contact.pk,
        "name": contact.name,
        "title": contact.title,
        "agency": contact.agency,
        "category": contact.category,
        "category_label": contact.get_category_display(),
        "phone": contact.phone_primary,
        "phone_alt": contact.phone_secondary,
        "available_24h": contact.available_24h,
    }


def serialize_tree(plan: EmergencyActionPlan, level: str) -> list[dict[str, Any]]:
    def convert(items: list[dict]) -> list[dict[str, Any]]:
        return [
            {"contact": item["contact"].pk, "note": item["node"].note, "children": convert(item["children"])}
            for item in items
        ]

    return convert(plan.call_tree(level))


def _walk(items: Any, depth: int = 0):
    if not isinstance(items, list):
        raise TreeError("Each level of the flowchart must be a list.")
    if depth >= MAX_DEPTH:
        raise TreeError(f"The flowchart can be at most {MAX_DEPTH} calls deep.")
    for item in items:
        if not isinstance(item, dict) or "contact" not in item:
            raise TreeError("Each box needs a contact.")
        yield item, depth
        yield from _walk(item.get("children", []), depth + 1)


@transaction.atomic
def save_tree(plan: EmergencyActionPlan, level: str, tree: list[dict[str, Any]]) -> int:
    """Replace one level's flowchart with ``tree``. Returns the number of boxes."""
    if level not in plan.template.level_codes:
        raise TreeError(f"Unknown emergency level {level!r}.")
    items = list(_walk(tree))
    if len(items) > MAX_NODES:
        raise TreeError(f"A flowchart can hold at most {MAX_NODES} boxes.")
    contact_ids = []
    for item, _depth in items:
        try:
            contact_ids.append(int(item["contact"]))
        except (TypeError, ValueError) as exc:
            raise TreeError("Contact ids must be numbers.") from exc
    if len(contact_ids) != len(set(contact_ids)):
        raise TreeError("A contact can appear only once in each flowchart.")
    allowed = set(
        Contact.objects.filter(organization=plan.organization, pk__in=contact_ids).values_list("pk", flat=True)
    )
    if allowed != set(contact_ids):
        raise TreeError("One or more contacts do not belong to this organization.")

    CallTreeNode.objects.filter(plan=plan, level=level).delete()

    def create(children: list[dict[str, Any]], parent: CallTreeNode | None) -> int:
        count = 0
        for position, child in enumerate(children):
            node = CallTreeNode.objects.create(
                plan=plan,
                level=level,
                contact_id=int(child["contact"]),
                parent=parent,
                position=position,
                note=str(child.get("note", ""))[:200],
            )
            count += 1 + create(child.get("children", []), node)
        return count

    return create(tree, None)


def seed_from_template(plan: EmergencyActionPlan, level: str) -> int:
    """Build a starter flowchart from the template, using the organization's contacts by category."""
    contacts = list(Contact.objects.filter(organization=plan.organization, is_active=True).order_by("pk"))
    by_category: dict[str, list[Contact]] = {}
    for contact in contacts:
        by_category.setdefault(contact.category, []).append(contact)
    used: set[int] = set()

    def build(spec: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for entry in spec:
            category = entry.get("category")
            pool = [c for c in by_category.get(category, []) if c.pk not in used]
            chosen = pool if category in FAN_OUT_CATEGORIES else pool[:1]
            used.update(c.pk for c in chosen)
            children = build(entry.get("children", []))
            if not chosen:
                out.extend(children)  # skip a missing role but keep the people it would call
                continue
            for index, contact in enumerate(chosen):
                out.append({"contact": contact.pk, "note": "", "children": children if index == 0 else []})
        return out

    tree = build(plan.template.call_tree(level))
    return save_tree(plan, level, tree)
