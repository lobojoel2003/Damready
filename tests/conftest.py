from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.contrib.gis.geos import MultiPolygon, Point, Polygon

from damready.core.models import Membership, Organization
from damready.dams.models import Dam
from damready.inundation.models import InundationMap
from damready.plans.models import Contact, ContactCategory, EmergencyActionPlan

DAM_LON, DAM_LAT = -89.9314, 43.4721


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.DAMREADY_TILE_CACHE_DIR = tmp_path / "tiles"


@pytest.fixture
def organization(db):
    return Organization.objects.create(name="Willow Creek Lake Association", state="WI", kind="hoa")


@pytest.fixture
def user(organization):
    user = get_user_model().objects.create_user("owner", "owner@example.org", "a-long-password-1")
    Membership.objects.create(user=user, organization=organization, role=Membership.Role.ADMIN)
    return user


@pytest.fixture
def viewer(organization):
    user = get_user_model().objects.create_user("viewer", "viewer@example.org", "a-long-password-1")
    Membership.objects.create(user=user, organization=organization, role=Membership.Role.VIEWER)
    return user


@pytest.fixture
def outsider(db):
    other = Organization.objects.create(name="Someone Else", state="RI")
    user = get_user_model().objects.create_user("outsider", "out@example.org", "a-long-password-1")
    Membership.objects.create(user=user, organization=other, role=Membership.Role.ADMIN)
    return user


@pytest.fixture
def client_owner(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def dam(organization):
    return Dam.objects.create(
        organization=organization,
        name="Willow Creek Dam",
        nid_id="WI90001",
        state="WI",
        county="Juniper",
        nearest_city="Alder Falls",
        location=Point(DAM_LON, DAM_LAT, srid=4326),
        hazard_class="high",
        height_ft=28,
        directions="Take County Hwy K north.",
        description="Earth embankment.",
    )


@pytest.fixture
def plan(dam):
    return EmergencyActionPlan.objects.create(dam=dam, template_code="WI")


def make_contact(organization, category, name, phone="(608) 555-0100", email="", **extra):
    return Contact.objects.create(
        organization=organization, category=category, name=name, phone_primary=phone, email=email, **extra
    )


@pytest.fixture
def contacts(organization):
    C = ContactCategory
    return {
        "owner": make_contact(organization, C.OWNER, "Harold Owner", "(608) 555-0142", "harold@example.org"),
        "operator": make_contact(organization, C.OPERATOR, "Dana Operator", "(608) 555-0117", "dana@example.org"),
        "engineer": make_contact(organization, C.ENGINEER, "Priya Engineer", "(608) 555-0163"),
        "911": make_contact(organization, C.EMERGENCY_911, "County 911", "911"),
        "ema": make_contact(organization, C.LOCAL_EMA, "Marcus EMA", "(608) 555-0128", "ema@example.gov"),
        "state": make_contact(organization, C.STATE_DAM_SAFETY, "State Engineer", "(608) 555-0155", "s@example.gov"),
        "nws": make_contact(organization, C.NWS, "NWS Forecaster", "(608) 555-0190"),
        "camp": make_contact(organization, C.DOWNSTREAM, "Pine Hollow Camp", "(608) 555-0172", "camp@example.net"),
        "miller": make_contact(organization, C.DOWNSTREAM, "Miller family", "(608) 555-0151"),
    }


def square(lon: float, lat: float, size: float = 0.01) -> MultiPolygon:
    ring = ((lon, lat), (lon + size, lat), (lon + size, lat - size), (lon, lat - size), (lon, lat))
    return MultiPolygon(Polygon(ring), srid=4326)


@pytest.fixture
def flood_map(plan):
    return InundationMap.objects.create(plan=plan, name="Sunny-day breach", boundary=square(DAM_LON, DAM_LAT, 0.03))
