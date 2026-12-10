import json

import pytest
from django.urls import reverse

from damready.documents.flowchart import flatten_call_order, flowchart_svg
from damready.plans import calltree
from damready.plans.models import CallTreeNode
from tests.conftest import make_contact


def tree_for(contacts):
    return [
        {
            "contact": contacts["owner"].pk,
            "note": "Starts the calls",
            "children": [
                {"contact": contacts["911"].pk, "children": [{"contact": contacts["ema"].pk, "children": []}]},
                {"contact": contacts["state"].pk, "children": []},
            ],
        }
    ]


def test_save_and_serialize_round_trip(plan, contacts):
    count = calltree.save_tree(plan, "L3", tree_for(contacts))
    assert count == 4
    data = calltree.serialize_tree(plan, "L3")
    assert data[0]["contact"] == contacts["owner"].pk
    assert data[0]["note"] == "Starts the calls"
    assert [c["contact"] for c in data[0]["children"]] == [contacts["911"].pk, contacts["state"].pk]
    assert data[0]["children"][0]["children"][0]["contact"] == contacts["ema"].pk
    # replacing a level removes the old boxes
    calltree.save_tree(plan, "L3", [{"contact": contacts["owner"].pk}])
    assert CallTreeNode.objects.filter(plan=plan, level="L3").count() == 1


@pytest.mark.parametrize(
    "bad, message",
    [
        (lambda c: [{"contact": c["owner"].pk}, {"contact": c["owner"].pk}], "only once"),
        (lambda c: [{"no": "contact"}], "needs a contact"),
        (lambda c: [{"contact": "abc"}], "numbers"),
        (lambda c: {"contact": 1}, "list"),
        (lambda c: [{"contact": c["owner"].pk, "children": "nope"}], "list"),
    ],
)
def test_save_rejects_bad_trees(plan, contacts, bad, message):
    with pytest.raises(calltree.TreeError, match=message):
        calltree.save_tree(plan, "L1", bad(contacts))


def test_save_rejects_other_organizations_contacts(plan, contacts, db):
    from damready.core.models import Organization

    other = make_contact(Organization.objects.create(name="Other"), "other", "Stranger")
    with pytest.raises(calltree.TreeError, match="do not belong"):
        calltree.save_tree(plan, "L1", [{"contact": other.pk}])


def test_save_rejects_unknown_level_and_deep_trees(plan, contacts):
    with pytest.raises(calltree.TreeError, match="Unknown emergency level"):
        calltree.save_tree(plan, "L9", [])
    chain = None
    for contact in list(contacts.values())[: calltree.MAX_DEPTH + 1]:
        chain = {"contact": contact.pk, "children": [chain] if chain else []}
    with pytest.raises(calltree.TreeError, match="deep"):
        calltree.save_tree(plan, "L1", [chain])


def test_seed_from_template_places_contacts_by_role(plan, contacts):
    count = calltree.seed_from_template(plan, "L3")
    tree = plan.call_tree("L3")
    assert tree[0]["contact"] == contacts["owner"]
    first_calls = [item["contact"] for item in tree[0]["children"]]
    assert first_calls[0] == contacts["911"]
    ema = tree[0]["children"][0]["children"][0]
    assert ema["contact"] == contacts["ema"]
    # every downstream contact is warned by emergency management
    names = {item["contact"].name for item in ema["children"]}
    assert {"Pine Hollow Camp", "Miller family", "NWS Forecaster"} <= names
    assert count == CallTreeNode.objects.filter(plan=plan, level="L3").count()


def test_seed_skips_missing_roles_but_keeps_their_children(plan, organization):
    make_contact(organization, "owner", "Owner")
    make_contact(organization, "local_ema", "EMA")  # no 911 contact
    calltree.seed_from_template(plan, "L3")
    tree = plan.call_tree("L3")
    assert tree[0]["children"][0]["contact"].name == "EMA"


def test_api_get_and_post(client_owner, plan, contacts):
    url = reverse("plans:calltree_api", args=[plan.pk, "L2"])
    response = client_owner.post(url, json.dumps({"tree": tree_for(contacts)}), content_type="application/json")
    assert response.status_code == 200
    assert response.json()["saved"] == 4
    assert client_owner.get(url).json()["tree"][0]["contact"] == contacts["owner"].pk
    bad = client_owner.post(url, "not json", content_type="application/json")
    assert bad.status_code == 400
    dup = [{"contact": contacts["owner"].pk}, {"contact": contacts["owner"].pk}]
    assert client_owner.post(url, json.dumps({"tree": dup}), content_type="application/json").status_code == 400
    assert client_owner.get(reverse("plans:calltree_api", args=[plan.pk, "L9"])).status_code == 404


def test_viewer_cannot_save(client, viewer, plan, contacts):
    client.force_login(viewer)
    url = reverse("plans:calltree_api", args=[plan.pk, "L1"])
    assert client.get(url).status_code == 200
    assert client.post(url, json.dumps({"tree": []}), content_type="application/json").status_code == 403


def test_builder_page_and_seed_views(client_owner, plan, contacts):
    response = client_owner.get(reverse("plans:calltree", args=[plan.pk, "L1"]))
    assert response.status_code == 200
    assert b"Who calls whom" in response.content
    assert b"contacts-data" in response.content
    client_owner.post(reverse("plans:calltree_seed", args=[plan.pk, "L1"]))
    assert plan.call_nodes.filter(level="L1").exists()
    client_owner.post(reverse("plans:calltree_seed", args=[plan.pk, "L2"]), {"from_level": "L1"})
    assert calltree.serialize_tree(plan, "L2") == calltree.serialize_tree(plan, "L1")
    assert client_owner.get(reverse("plans:calltree", args=[plan.pk, "LX"])).status_code == 404


def test_svg_shows_contacts_in_order(client_owner, plan, contacts):
    calltree.save_tree(plan, "L3", tree_for(contacts))
    svg = flowchart_svg(plan, "L3")
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "Harold Owner" in svg and "(608) 555-0142" in svg
    assert "Event detected by observer" in svg
    response = client_owner.get(reverse("plans:calltree_svg", args=[plan.pk, "L3"]))
    assert response["Content-Type"] == "image/svg+xml"


def test_svg_escapes_text(plan, organization):
    contact = make_contact(organization, "owner", "<script>alert(1)</script>")
    calltree.save_tree(plan, "L1", [{"contact": contact.pk}])
    svg = flowchart_svg(plan, "L1")
    assert "<script>" not in svg
    assert "&lt;script&gt;" in svg


def test_many_leaves_are_stacked_to_keep_chart_narrow(plan, organization, contacts):
    leaves = [make_contact(organization, "downstream", f"Home {i}") for i in range(6)]
    tree = [{"contact": contacts["owner"].pk, "children": [{"contact": c.pk} for c in leaves]}]
    calltree.save_tree(plan, "L3", tree)
    svg = flowchart_svg(plan, "L3")
    width = int(svg.split('width="')[1].split('"')[0])
    assert width < 400  # six boxes side by side would be ~1500 px


def test_flatten_call_order(plan, contacts):
    calltree.save_tree(plan, "L3", tree_for(contacts))
    rows = flatten_call_order(plan, "L3")
    assert [(r["contact"].name, r["depth"], r["order"]) for r in rows] == [
        ("Harold Owner", 0, 1),
        ("County 911", 1, 1),
        ("Marcus EMA", 2, 1),
        ("State Engineer", 1, 2),
    ]
    assert rows[1]["caller"] == "Harold Owner"
