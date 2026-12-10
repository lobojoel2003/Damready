import pytest
from django.urls import reverse

from damready import __version__
from damready.core.models import Membership, Organization
from damready.version import BuildInfo, get_build_info


def test_version_is_semver():
    parts = __version__.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)


def test_build_info_label(monkeypatch):
    monkeypatch.setenv("DAMREADY_BUILD", "42")
    monkeypatch.setenv("DAMREADY_COMMIT", "1a2b3c4d5e6f")
    info = get_build_info()
    assert info.label == f"{__version__} (build 42, 1a2b3c4)"
    assert BuildInfo(version="1.0.0", build="", commit="", built_at="").label == "1.0.0"


@pytest.mark.django_db
def test_healthz_reports_version(client, monkeypatch):
    monkeypatch.setenv("DAMREADY_BUILD", "7")
    response = client.get(reverse("core:healthz"))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["version"] == __version__
    assert body["build"] == "7"


@pytest.mark.django_db
def test_home_is_public_and_shows_build(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Start your plan" in response.content
    assert __version__.encode() in response.content


def test_home_redirects_signed_in_user(client_owner):
    response = client_owner.get("/")
    assert response.status_code == 302
    assert response.url == reverse("core:dashboard")


@pytest.mark.django_db
def test_signup_creates_organization_and_admin_membership(client):
    response = client.post(
        reverse("core:signup"),
        {
            "username": "newowner",
            "email": "new@example.org",
            "password1": "correct-horse-battery-9",
            "password2": "correct-horse-battery-9",
            "organization_name": "Camp Tamarack",
            "organization_kind": "camp",
            "state": "wi",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("dams:new")
    org = Organization.objects.get(name="Camp Tamarack")
    assert org.state == "WI"
    assert org.slug == "camp-tamarack"
    membership = Membership.objects.get(organization=org)
    assert membership.role == Membership.Role.ADMIN and membership.can_edit


def test_organization_slugs_are_unique(db):
    a = Organization.objects.create(name="Lake Assoc")
    b = Organization.objects.create(name="Lake Assoc")
    assert a.slug != b.slug


def test_dashboard_lists_plans_with_readiness(client_owner, plan):
    response = client_owner.get(reverse("core:dashboard"))
    assert response.status_code == 200
    assert b"Willow Creek Dam" in response.content
    assert b"Inundation map" in response.content  # an open to-do


def test_dashboard_requires_login(client, db):
    response = client.get(reverse("core:dashboard"))
    assert response.status_code == 302
    assert "/accounts/login/" in response.url


@pytest.mark.django_db
def test_healthz_bypasses_host_check_and_https_redirect(client, settings):
    settings.ALLOWED_HOSTS = ["damready.example.org"]
    settings.SECURE_SSL_REDIRECT = True
    response = client.get("/healthz", HTTP_HOST="10.0.0.5:8000")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    # other pages still enforce both
    assert client.get("/", HTTP_HOST="damready.example.org").status_code == 301
