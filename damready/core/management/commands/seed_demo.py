"""Load a complete, FICTIONAL demo plan: Willow Creek Dam, Wisconsin.

Every name, phone number (555-01xx, reserved for fiction) and place in the
demo is made up, including the two county outlines. Used for screenshots,
the sample PDFs attached to releases, and to try Damready locally.
"""

from __future__ import annotations

import math
from datetime import timedelta
from itertools import pairwise
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import LineString, MultiPolygon, Point, Polygon
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from damready.core.models import Membership, Organization
from damready.dams.models import County, Dam, NIDDam
from damready.dams.nid import import_nid_csv
from damready.inundation.models import AtRiskFeature, InundationMap
from damready.inundation.services import update_downstream_counties
from damready.plans import calltree
from damready.plans.models import Contact, ContactCategory, EmergencyActionPlan, PlanHolder, PlanRevision
from damready.upkeep.models import AnnualReview, ContactConfirmation, Exercise

SAMPLE_CSV = Path(__file__).resolve().parents[3] / "dams" / "fixtures" / "nid_sample.csv"
DEMO_ORG = "Willow Creek Lake Association (demo)"
DEMO_USER = "demo"
DEMO_PASSWORD = "damready-demo"  # noqa: S105 - documented demo login

C = ContactCategory
CONTACTS = [
    # category, name, title, agency, phone, alt, email, 24h, confirmed days ago (None = never)
    (C.OWNER, "Harold Lindqvist", "President", "Willow Creek Lake Association", "(608) 555-0142", "(608) 555-0143", "harold@example.org", True, 41),
    (C.OPERATOR, "Dana Ruiz", "Dam tender", "Willow Creek Lake Association", "(608) 555-0117", "", "dana@example.org", True, 41),
    (C.ENGINEER, "Priya Natarajan, P.E.", "Consulting dam engineer", "Bluestem Engineering", "(608) 555-0163", "(608) 555-0164", "priya@example.com", False, 120),
    (C.EMERGENCY_911, "Juniper County 911 Dispatch", "Emergency dispatch", "Juniper County", "911", "(608) 555-0100", "", True, 200),
    (C.LOCAL_EMA, "Marcus Webb", "Emergency Management Director", "Juniper County Emergency Management", "(608) 555-0128", "(608) 555-0129", "mwebb@example.gov", True, 60),
    (C.STATE_DAM_SAFETY, "Duty dam safety engineer", "Dam safety engineer", "State dam safety program", "(608) 555-0155", "", "damsafety@example.gov", False, 300),
    (C.NWS, "Forecast office duty forecaster", "Hydrologist on duty", "National Weather Service", "(608) 555-0190", "", "", True, None),
    (C.LAW_ENFORCEMENT, "Juniper County Sheriff", "Shift supervisor", "Juniper County Sheriff's Office", "(608) 555-0105", "", "", True, 200),
    (C.DOWNSTREAM, "Pine Hollow Campground", "Camp host", "Pine Hollow Campground", "(608) 555-0172", "", "office@example.net", False, 410),
    (C.DOWNSTREAM, "Miller family", "Residents", "N4127 Willow Creek Rd", "(608) 555-0151", "", "", False, None),
    (C.UTILITY, "Juniper County Highway Dept.", "Patrol superintendent", "Juniper County", "(608) 555-0134", "", "highway@example.gov", False, 90),
    (C.CONTRACTOR, "Ostrowski Excavating", "Owner", "Ostrowski Excavating", "(608) 555-0177", "", "", False, 150),
]  # fmt: skip

CENTERLINE = [  # Willow Creek downstream of the dam (lon, lat)
    (-89.9314, 43.4721), (-89.9265, 43.4688), (-89.9196, 43.4661), (-89.9122, 43.4612), (-89.9051, 43.4583),
    (-89.8973, 43.4540), (-89.8902, 43.4491), (-89.8821, 43.4458), (-89.8735, 43.4419), (-89.8642, 43.4392),
    (-89.8551, 43.4350), (-89.8460, 43.4322), (-89.8372, 43.4278),
]  # fmt: skip

FEATURES = [
    # kind, name, address, lon, lat (or line), occupants, arrival min, depth ft, contact name, notes
    ("home", "Miller farmhouse", "N4127 Willow Creek Rd", -89.9241, 43.4669, 4, 6, 9.5, "Miller family", "Two adults, two children; dog."),
    ("road", "Willow Creek Rd crossing", "Culvert below the dam", [(-89.9236, 43.4705), (-89.9208, 43.4652)], None, 4, 12.0, "Juniper County Highway Dept.", "Close at Level 2."),
    ("campground", "Pine Hollow Campground", "W2210 Hollow Ln", -89.9089, 43.4597, 60, 14, 6.0, "Pine Hollow Campground", "Up to 60 campers May–October."),
    ("home", "Kowalczyk residence", "N3980 Hollow Ln", -89.9010, 43.4569, 3, 19, 4.5, None, ""),
    ("business", "Kettle Road Dairy barns", "W1876 Kettle Rd", -89.8936, 43.4524, 6, 24, 5.0, None, "Livestock: about 140 cows."),
    ("bridge", "County Hwy K bridge", "County Hwy K over Willow Creek", [(-89.8858, 43.4501), (-89.8792, 43.4436)], None, 29, 7.5, "Juniper County Highway Dept.", "Main route out of the valley."),
    ("home", "Alder Falls Rd homes (3)", "W1500–W1540 Alder Falls Rd", -89.8698, 43.4402, 9, 37, 3.0, None, ""),
    ("school", "Alder Falls Elementary", "210 Mill St, Alder Falls", -89.8521, 43.4349, 240, 48, 1.5, None, "School hours 7:45–3:15. Evacuate to the high school."),
]  # fmt: skip


def _valley_polygon() -> MultiPolygon:
    """A plausible flood outline: the creek's centreline buffered, wider downstream."""
    line = LineString(CENTERLINE, srid=4326).transform(5070, clone=True)
    n = len(line.coords)
    pieces = []
    for i, (x, y) in enumerate(line.coords):
        radius = 180 + 420 * (i / (n - 1)) + 60 * math.sin(i * 1.3)
        pieces.append(Point(x, y, srid=5070).buffer(radius, quadsegs=12))
    shape = pieces[0]
    for a, b in pairwise(pieces):
        shape = shape.union(a.union(b).convex_hull)
    shape = shape.simplify(8, preserve_topology=True)
    shape.transform(4326)
    return shape if isinstance(shape, MultiPolygon) else MultiPolygon(shape, srid=4326)


def _box(x0: float, y0: float, x1: float, y1: float) -> MultiPolygon:
    ring = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
    return MultiPolygon(Polygon(ring), srid=4326)


class Command(BaseCommand):
    help = "Create a complete FICTIONAL demo plan (login demo / damready-demo)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo organization first.")
        parser.add_argument("--no-pdf", action="store_true", help="Skip storing a PDF snapshot of revision 1.")

    @transaction.atomic
    def handle(self, *args, reset=False, no_pdf=False, **options):
        if reset:
            Organization.objects.filter(name=DEMO_ORG).delete()
        if Organization.objects.filter(name=DEMO_ORG).exists():
            self.stdout.write("Demo already loaded (use --reset to rebuild).")
            return

        with SAMPLE_CSV.open(encoding="utf-8", newline="") as stream:
            import_nid_csv(stream)
        County.objects.update_or_create(
            geoid="55901", defaults={"name": "Juniper", "state": "WI", "geom": _box(-90.10, 43.44, -89.88, 43.60)}
        )
        County.objects.update_or_create(
            geoid="55902", defaults={"name": "Kettle", "state": "WI", "geom": _box(-89.88, 43.30, -89.70, 43.60)}
        )

        now = timezone.now()
        today = timezone.localdate()
        user, created = get_user_model().objects.get_or_create(
            username=DEMO_USER, defaults={"email": "demo@example.org", "first_name": "Harold", "last_name": "Lindqvist"}
        )
        if created or reset:
            user.set_password(DEMO_PASSWORD)
            user.save()
        org = Organization.objects.create(
            name=DEMO_ORG, kind=Organization.Kind.HOA, state="WI", phone="(608) 555-0142", email="board@example.org"
        )
        Membership.objects.update_or_create(user=user, organization=org, defaults={"role": Membership.Role.ADMIN})

        dam = Dam.from_nid(NIDDam.objects.get(nid_id="WI90001"), org)
        dam.state_id = "WI-JUN-0417"
        dam.operator_name = "Dana Ruiz, dam tender"
        dam.directions = (
            "From Alder Falls take County Hwy K north 3.5 miles, turn left (west) on Willow Creek Rd. "
            "After 1.2 miles the association gate is on the right: code 4417, spare key with the dam tender. "
            "Park at the boat launch; the crest is a 200-foot walk east. Trucks can reach the spillway from the "
            "south access track in dry weather only."
        )
        dam.description = (
            "Homogeneous earth embankment, 28 ft high and 640 ft long, with a 12-ft-wide gravel crest. "
            "Uncontrolled concrete chute spillway at the right (east) abutment, 40 ft wide. 24-inch low-level "
            "outlet with a gate valve in the gate house at the left abutment; it can lower the lake about "
            "1 foot per day. Willow Creek flows south-east through farmland and Pine Hollow Campground to the "
            "village of Alder Falls, 4.2 miles downstream."
        )
        dam.save()

        plan = EmergencyActionPlan.objects.create(
            dam=dam, template_code="WI", prepared_by="Harold Lindqvist, President"
        )

        contacts = {}
        for category, name, title, agency, phone, alt, email, h24, confirmed in CONTACTS:
            contacts[name] = Contact.objects.create(
                organization=org, category=category, name=name, title=title, agency=agency, phone_primary=phone,
                phone_secondary=alt, email=email, available_24h=h24,
                last_confirmed_at=now - timedelta(days=confirmed) if confirmed is not None else None,
            )  # fmt: skip
        for contact in contacts.values():
            if contact.last_confirmed_at:
                confirmation = ContactConfirmation.objects.create(
                    contact=contact,
                    status=ContactConfirmation.Status.CONFIRMED,
                    phone_on_file=contact.phone_primary,
                    email_on_file=contact.email,
                    sent_at=contact.last_confirmed_at - timedelta(days=2),
                    responded_at=contact.last_confirmed_at,
                    submitted_phone_primary=contact.phone_primary,
                )
                ContactConfirmation.objects.filter(pk=confirmation.pk).update(created_at=confirmation.sent_at)

        for level in plan.template.level_codes:
            calltree.seed_from_template(plan, level)

        # Personalise the starter flowcharts: notes on the failure chart, and the
        # contractor called by the owner when a failure is developing.
        def find(nodes, pk):
            for node in nodes:
                if node["contact"] == pk:
                    return node
                hit = find(node.get("children", []), pk)
                if hit:
                    return hit
            return None

        tree = calltree.serialize_tree(plan, "imminent")
        dispatch = find(tree, contacts["Juniper County 911 Dispatch"].pk)
        if dispatch:
            dispatch["note"] = "Call first. Say: the dam is failing."
            sheriff = find(tree, contacts["Juniper County Sheriff"].pk)
            if sheriff is None:
                dispatch.setdefault("children", []).append({"contact": contacts["Juniper County Sheriff"].pk})
                sheriff = dispatch["children"][-1]
            sheriff["note"] = "Road closures and door-to-door warning"
        calltree.save_tree(plan, "imminent", tree)
        tree = calltree.serialize_tree(plan, "potential")
        if tree and not find(tree, contacts["Ostrowski Excavating"].pk):
            tree[0]["children"].append(
                {"contact": contacts["Ostrowski Excavating"].pk, "note": "Sand, rock and an excavator", "children": []}
            )
        calltree.save_tree(plan, "potential", tree)

        flood = InundationMap.objects.create(
            plan=plan,
            name="Sunny-day breach",
            source=InundationMap.Source.DSSWISE,
            scenario=InundationMap.Scenario.SUNNY_DAY,
            boundary=_valley_polygon(),
            prepared_by="Bluestem Engineering",
            prepared_on=today - timedelta(days=200),
            notes="FICTIONAL demo outline for illustration only.",
        )
        flood.source_file.save("demo-flood-area.geojson", ContentFile(flood.boundary.geojson.encode()), save=True)
        for position, (kind, name, address, *geo, occupants, arrival, depth, contact_name, notes) in enumerate(
            FEATURES
        ):
            geom = LineString(geo[0], srid=4326) if isinstance(geo[0], list) else Point(geo[0], geo[1], srid=4326)
            AtRiskFeature.objects.create(
                plan=plan, kind=kind, name=name, address=address, geom=geom, occupants=occupants,
                arrival_minutes=arrival, max_depth_ft=depth, contact=contacts.get(contact_name), notes=notes,
                position=position,
            )  # fmt: skip
        update_downstream_counties(dam)

        for name, organization, location in [
            ("Marcus Webb", "Juniper County Emergency Management", "EOC, 400 Courthouse Sq"),
            ("Juniper County 911 Dispatch", "Juniper County", "Dispatch console binder"),
            ("Dam safety engineer", "State dam safety program", "Regional office"),
            ("Dana Ruiz", "Willow Creek Lake Association", "Gate house and truck"),
        ]:
            PlanHolder.objects.create(
                plan=plan,
                name=name,
                organization=organization,
                location=location,
                provided_on=today - timedelta(days=330),
                revision_held=1,
            )

        Exercise.objects.create(
            plan=plan, kind=Exercise.Kind.TABLETOP, status=Exercise.Status.COMPLETED,
            scheduled_for=today - timedelta(days=335), conducted_on=today - timedelta(days=335),
            location="Alder Falls fire hall", facilitator="Marcus Webb",
            participants="Harold Lindqvist (owner)\nDana Ruiz (dam tender)\nMarcus Webb (County EM)\nJuniper County 911\nAlder Falls Fire",
            scenario="Seepage carrying soil at the left toe after 4 inches of rain overnight.",
            findings="Calls reached everyone within 22 minutes. The campground had no after-hours number.",
            follow_up="Added the camp host's cell. Highway Dept. to pre-stage barricades for Willow Creek Rd.",
        )  # fmt: skip
        Exercise.objects.create(
            plan=plan, kind=Exercise.Kind.DRILL, status=Exercise.Status.COMPLETED,
            scheduled_for=today - timedelta(days=58), conducted_on=today - timedelta(days=58),
            location="Willow Creek Dam", facilitator="Harold Lindqvist",
            participants="Harold Lindqvist\nDana Ruiz\nJuniper County 911 (call test)",
            scenario="Level 2 call-down drill: water within 1 ft of the crest.",
            findings="All Level 2 calls completed in 14 minutes. Engineer reached on the alternate number.",
        )  # fmt: skip
        AnnualReview.objects.create(
            plan=plan, reviewed_on=today - timedelta(days=40), reviewed_by="Harold Lindqvist", contacts_verified=True,
            maps_current=True, changes_made="Updated the campground contact; added the County Hwy K bridge.",
            submitted_to_agency_on=today - timedelta(days=35),
        )  # fmt: skip

        revision = PlanRevision.objects.create(
            plan=plan, version=1, revised_on=today - timedelta(days=340), summary="First plan, adopted by the board.",
            revised_by=user,
        )  # fmt: skip
        plan.version = 1
        plan.status = EmergencyActionPlan.Status.ACTIVE
        plan.effective_date = today - timedelta(days=340)
        plan.save()
        if not no_pdf:
            from damready.documents.pdf import render_plan_pdf

            revision.pdf.save("Willow-Creek-Dam-EAP.pdf", ContentFile(render_plan_pdf(plan)), save=True)
        Exercise.objects.create(
            plan=plan, kind=Exercise.Kind.DRILL, scheduled_for=today + timedelta(days=24), auto_scheduled=True,
            scenario="Annual drill or orientation seminar", location="Willow Creek Dam",
        )  # fmt: skip

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo loaded: sign in as '{DEMO_USER}' with password '{DEMO_PASSWORD}' (plan #{plan.pk})."
            )
        )
