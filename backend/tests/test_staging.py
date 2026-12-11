import base64
from django.test import Client

def test_staging_access(monkeypatch):
    monkeypatch.setenv("STAGING_ACCESS_ENABLED","1")
    monkeypatch.setenv("STAGING_ACCESS_PASSWORD","test-secret")
    client=Client()
    assert client.get("/health/live/").status_code==200
    assert client.get("/api/v1/campuses/").status_code==401
    assert client.get("/admin/", HTTP_AUTHORIZATION="Basic invalid").status_code==401
    token=base64.b64encode(b"nestly:test-secret").decode()
    assert client.get("/admin/", HTTP_AUTHORIZATION="Basic "+token).status_code==302

def test_staging_disabled(monkeypatch):
    monkeypatch.delenv("STAGING_ACCESS_ENABLED",raising=False)
    assert Client().get("/admin/").status_code==302

def test_staging_transport_access_preserves_application_session_csrf_and_roles(monkeypatch, db):
    from django.contrib.auth import get_user_model
    from campuses.models import Campus
    import json

    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    monkeypatch.setenv("STAGING_ACCESS_PASSWORD", "synthetic-transport-gateway")
    monkeypatch.delenv("NESTLY_TEST_PAYMENT_SECRET", raising=False)
    customer = get_user_model().objects.create_user(username="synthetic-preview-buyer", password="isolated-test-only")
    assert not customer.is_staff
    campus=Campus.objects.create(name="Synthetic preview campus", slug="synthetic-preview", active=True)
    report=f"/api/v1/campuses/{campus.slug}/reconciliation/report.pdf"
    token = base64.b64encode(b"synthetic-transport-gateway").decode()
    client = Client(enforce_csrf_checks=True, HTTP_X_NESTLY_STAGING_TRANSPORT=token)

    session = client.get("/api/v1/session/")
    assert session.status_code == 200
    assert not session.json()["authenticated"]
    assert "HTTP_AUTHORIZATION" not in session.wsgi_request.META
    assert "HTTP_X_NESTLY_STAGING_TRANSPORT" not in session.wsgi_request.META
    assert Client(HTTP_X_NESTLY_STAGING_TRANSPORT="invalid").get("/api/v1/session/").status_code == 401
    assert "no-store" in session.headers["Cache-Control"]
    assert client.get("/api/v1/orders/").status_code in (401, 403)
    assert client.get("/api/v1/settlements/report.pdf").status_code in (401, 403)
    login = json.dumps({"username":"synthetic-preview-buyer","password":"isolated-test-only"})
    assert client.post("/api/v1/session/", login, content_type="application/json").status_code == 403
    response = client.post("/api/v1/session/", login, content_type="application/json", HTTP_X_CSRFTOKEN=session.json()["csrf"])
    assert response.status_code == 200
    assert response.json()["authenticated"]
    assert client.get("/api/v1/orders/").status_code == 200
    assert client.get("/api/v1/settlements/report.pdf").status_code == 200  # personal, role-scoped report
    assert client.get(report).status_code == 403
    assert client.delete("/api/v1/session/").status_code == 403
    assert client.delete("/api/v1/session/",HTTP_X_CSRFTOKEN=response.json()["csrf"]).status_code == 200
    assert not client.get("/api/v1/session/").json()["authenticated"]


def test_session_display_name_is_own_first_name_only(db):
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.create_user(
        username="synthetic-id-823", first_name=" Ada ",
        last_name="Synthetic surname", email="private@example.invalid",
    )
    client = Client()
    guest = client.get("/api/v1/session/").json()
    assert guest["display_name"] is None
    assert guest["roles"] == []
    assert set(guest) == {"authenticated", "csrf", "username", "display_name", "roles"}
    client.force_login(user)
    response = client.get("/api/v1/session/")
    body = response.json()
    assert body["display_name"] == "Ada"
    assert body["username"] == "synthetic-id-823"
    assert set(body) == {"authenticated", "csrf", "username", "display_name", "roles"}
    assert body["roles"] == []
    assert "no-store" in response["Cache-Control"]


def test_session_roles_are_own_active_campus_roles_only(db):
    from django.contrib.auth import get_user_model
    from accounts.models import RoleAssignment
    from campuses.models import Campus
    users = get_user_model().objects
    user = users.create_user(username="role-owner")
    other = users.create_user(username="role-other")
    first = Campus.objects.create(name="First", slug="role-first", active=True)
    second = Campus.objects.create(name="Second", slug="role-second", active=True)
    inactive = Campus.objects.create(name="Inactive", slug="role-inactive", active=False)
    for owner, campus, role in [(user, first, "merchant"), (user, second, "merchant"), (user, first, "runner"), (user, inactive, "operations"), (other, first, "customer"), (other, first, "operations")]:
        RoleAssignment.objects.create(user=owner, campus=campus, role=role)
    client = Client()
    client.force_login(user)
    response = client.get("/api/v1/session/")
    assert response.json()["roles"] == ["merchant", "runner"]
    assert "no-store" in response["Cache-Control"]
    client.force_login(other)
    assert client.get("/api/v1/session/").json()["roles"] == ["customer", "operations"]
    client.logout()
    assert client.get("/api/v1/session/").json()["roles"] == []
