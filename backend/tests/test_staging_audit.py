import json
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.contrib.auth import get_user_model


def test_audit_refuses_unprotected_environment(monkeypatch):
    monkeypatch.delenv("STAGING_ACCESS_ENABLED", raising=False)
    with pytest.raises(CommandError, match="Protected staging"):
        call_command("audit_staging")


@pytest.mark.django_db(transaction=True)
def test_audit_counts_without_disclosing_identity(monkeypatch):
    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    user = get_user_model().objects.create_user(
        username="private-audit-identity", email="private-audit@example.invalid",
        password="isolated-test-password", is_staff=True)
    out = StringIO()
    call_command("audit_staging", stdout=out)
    raw = out.getvalue()
    result = json.loads(raw)
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["counts"]["accounts.User"] >= 1
    assert result["privileged"]["staff"] >= 1
    assert not result["provenance_certified"]
    assert not result["public_media_certified"]
    assert not result["credential_hygiene_certified"]
    assert not result["effective_payment_configuration_certified"]
    assert "private-audit" not in raw
    assert "isolated-test-password" not in raw
    assert get_user_model().objects.filter(pk=user.pk).exists()


@pytest.mark.parametrize("render_flag,service_id,expected,preview", [
    ("true", "", None, "false"),
    ("true", "srv-right", None, "false"),
    ("true", "srv-wrong", "srv-right", "false"),
    ("true", "srv-right", "srv-right", "true"),
    ("", "", "srv-right", "false"),
])
def test_refuses_unconfirmed_render_context(monkeypatch, render_flag, service_id, expected, preview):
    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    monkeypatch.setenv("RENDER", render_flag)
    monkeypatch.setenv("RENDER_SERVICE_ID", service_id)
    monkeypatch.setenv("IS_PULL_REQUEST", preview)
    out = StringIO()
    with pytest.raises(CommandError, match="confirmed Render staging service"):
        call_command("audit_staging", stdout=out, expected_render_service_id=expected)
    assert out.getvalue() == ""


def test_refuses_non_postgresql(monkeypatch):
    from django.db import connections
    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    monkeypatch.setattr(connections["default"], "vendor", "sqlite")
    with pytest.raises(CommandError, match="PostgreSQL read-only"):
        call_command("audit_staging")


@pytest.mark.django_db(transaction=True)
def test_refuses_existing_transaction_without_disrupting_caller(monkeypatch):
    from django.db import transaction
    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    with transaction.atomic():
        user = get_user_model().objects.create(username="isolated-caller")
        with pytest.raises(CommandError, match="independent audit transaction"):
            call_command("audit_staging")
        assert get_user_model().objects.filter(pk=user.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_postgresql_read_only_repeatable_read_uses_counts_only(monkeypatch):
    from django.db import connection
    from django.contrib.sessions.models import Session
    from django.utils import timezone

    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("RENDER_SERVICE_ID", "srv-synthetic")
    monkeypatch.setenv("IS_PULL_REQUEST", "false")
    user = get_user_model().objects.create_user(
        username="audit-synthetic-username", email="audit-synthetic@example.invalid",
        password="synthetic-plaintext-password", first_name="Synthetic-Private-Name")
    session = Session.objects.create(session_key="synthetic-private-session-key",
                                     session_data="private-session-content", expire_date=timezone.now())
    expected_row = get_user_model().objects.values().get(pk=user.pk)
    sqls, statuses = [], []

    def observe(execute, sql, params, many, context):
        sqls.append(sql)
        if sql.lstrip().upper().startswith("SELECT") and not statuses:
            cursor = context["cursor"].cursor
            cursor.execute("SHOW transaction_read_only")
            statuses.append(cursor.fetchone()[0])
            cursor.execute("SHOW transaction_isolation")
            statuses.append(cursor.fetchone()[0])
        return execute(sql, params, many, context)

    out = StringIO()
    with connection.execute_wrapper(observe):
        call_command("audit_staging", stdout=out, expected_render_service_id="srv-synthetic")

    assert statuses == ["on", "repeatable read"]
    assert sqls[0].upper().startswith("SET TRANSACTION ")
    assert sqls[1].upper().startswith("SET LOCAL STATEMENT_TIMEOUT ")
    assert all(sql.lstrip().upper().startswith("SELECT COUNT(") for sql in sqls[2:])
    result = json.loads(out.getvalue())
    assert result["counts"]["sessions.Session"] >= 1
    assert all(type(n) is int for n in result["counts"].values())
    for private in (user.username, user.email, user.password, user.first_name, session.session_key,
                    session.session_data, "synthetic-plaintext-password", "srv-synthetic"):
        assert private not in out.getvalue()
    assert get_user_model().objects.values().get(pk=user.pk) == expected_row
    assert Session.objects.get(pk=session.pk).session_data == session.session_data


@pytest.mark.django_db(transaction=True)
def test_database_failure_emits_no_details_or_partial_report(monkeypatch):
    from django.db import connection
    monkeypatch.setenv("STAGING_ACCESS_ENABLED", "1")

    def fail_after_first_count(execute, sql, params, many, context):
        if "COUNT(" in sql.upper() and "accounts_roleassignment" in sql:
            raise CommandError("private-db-error-marker")
        return execute(sql, params, many, context)

    out = StringIO()
    with connection.execute_wrapper(fail_after_first_count):
        with pytest.raises(CommandError, match=r"^Staging inventory failed; details suppressed\.$"):
            call_command("audit_staging", stdout=out)
    assert out.getvalue() == ""
    assert not connection.in_atomic_block
