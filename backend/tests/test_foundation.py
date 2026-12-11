import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction, connection
from campuses.models import Campus
from accounts.models import RoleAssignment

@pytest.mark.django_db
def test_health(client):
    assert client.get("/health/live/").status_code == 200
    assert client.get("/health/ready/").status_code == 200
    assert connection.vendor == "postgresql"

@pytest.mark.django_db
def test_campus_roles_unique():
    user = get_user_model().objects.create_user(username="test")
    campus = Campus.objects.create(name="Test", slug="test")
    assert not campus.active
    RoleAssignment.objects.create(user=user, campus=campus, role="runner")
    with pytest.raises(IntegrityError), transaction.atomic():
        RoleAssignment.objects.create(user=user, campus=campus, role="runner")

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.db import close_old_connections, connections

@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_role_assignment():
    user = get_user_model().objects.create_user(username="concurrent")
    campus = Campus.objects.create(name="Race test", slug="race-test")
    barrier = Barrier(8)
    def assign():
        close_old_connections()
        try:
            barrier.wait(timeout=15)
            with transaction.atomic():
                RoleAssignment.objects.create(user_id=user.pk, campus_id=campus.pk, role="runner")
            return True
        except IntegrityError:
            return False
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: assign(), range(8)))
    assert sum(results) == 1
    assert RoleAssignment.objects.filter(user=user, campus=campus, role="runner").count() == 1

@pytest.mark.django_db
def test_campus_role_scope():
    from accounts.permissions import has_campus_role
    user = get_user_model().objects.create_user(username="scoped")
    first = Campus.objects.create(name="First", slug="first", active=True)
    second = Campus.objects.create(name="Second", slug="second", active=True)
    RoleAssignment.objects.create(user=user, campus=first, role="runner")
    assert has_campus_role(user, first.pk, "runner")
    assert not has_campus_role(user, second.pk, "runner")
    assert not has_campus_role(user, first.pk, "operations")
    first.active = False
    first.save(update_fields=["active"])
    assert not has_campus_role(user, first.pk, "runner")
