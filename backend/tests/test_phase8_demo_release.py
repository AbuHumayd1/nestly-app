"""Isolated runbook state-machine tests; no hosted database, media or account access."""
import io
import json
import os
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.storage import default_storage
from django.utils import timezone
from rest_framework.test import APIClient

from campuses.models import Campus
from marketplace.management.commands import publish_phase8_demo_catalogue as release
from marketplace.models import Merchant, PreviewCatalogueBatch, Product
from orders.models import Order, OrderLine, Payment

REVISION = "1" * 40
pytestmark = pytest.mark.django_db(transaction=True, reset_sequences=True)


@pytest.fixture
def rehearsal(tmp_path, monkeypatch, settings):
    settings.MEDIA_ROOT = tmp_path / "media"
    real_assets = os.getenv("NESTLY_PR22_TEST_ASSETS")
    if real_assets:
        assets = Path(real_assets)
    else:
        assets = tmp_path / "assets"
        assets.mkdir()
        mock_bytes = io.BytesIO()
        Image.new("RGB", (30, 30), "#deb285").save(mock_bytes, format="JPEG")
        image = mock_bytes.getvalue()
        _, _, rows = release.validate_manifest()
        names = {r["key"]: release.source_info(r)[1] for r in rows}
        for name in names.values():
            (assets / name).write_bytes(image)
        monkeypatch.setattr(release, "source_info", lambda row: (release.digest(image), names[row["key"]]))

    old = io.BytesIO()
    Image.new("RGB", (32, 32), (79, 53, 212)).save(old, format="JPEG")
    monkeypatch.setattr(release, "OLD_IMAGE_SHA", release.digest(old.getvalue()))
    path = default_storage.save("products/original-purple.jpg", ContentFile(old.getvalue()))
    campus = Campus.objects.create(name="Staging Acceptance", slug=release.CAMPUS, active=True)
    user = get_user_model().objects.create_user(username="isolated_customer")
    merchant = Merchant.objects.create(campus=campus, owner=user, name="STAGING TEST merchant",
                                       approved=True, active=True)
    anchor = Product.objects.create(merchant=merchant, name="STAGING TEST rice — synthetic",
                                    description="Existing preview disclosure.", category="eats",
                                    price_kobo=125000, stock=8, active=True, image=path)
    assert anchor.pk == merchant.pk == 1
    return assets, campus, merchant, anchor, user


def command(assets, **kwargs):
    out = io.StringIO()
    call_command("publish_phase8_demo_catalogue", revision=REVISION, local_rehearsal=True,
                 asset_dir=str(assets), stdout=out, **kwargs)
    return json.loads(out.getvalue())


def history(customer, campus, merchant, product):
    order = Order.objects.create(customer=customer, campus=campus, merchant=merchant,
                                 expires_at=timezone.now(), idempotency_key=uuid4(), total_kobo=product.price_kobo)
    OrderLine.objects.create(order=order, product=product, name=product.name,
                             quantity=1, unit_kobo=product.price_kobo)
    Payment.objects.create(order=order, amount_kobo=product.price_kobo)


def snapshots():
    return [list(m.objects.order_by("pk").values()) for m in (Order, OrderLine, Payment)]


def test_preflight_apply_repeat_recover_without_rewriting_history(rehearsal):
    assets, campus, merchant, anchor, user = rehearsal
    original = release.display(anchor)
    history(user, campus, merchant, anchor)
    previous_history = snapshots()
    preflight = command(assets)
    assert preflight["state"] == "publication-ready" and preflight["writes"] == 0
    assert preflight["products_to_update"] == 1 and preflight["products_to_create"] == 21
    assert not default_storage.exists(release.MEDIA_PREFIX)
    assert not PreviewCatalogueBatch.objects.exists() and Product.objects.count() == 1
    result = command(assets, mode="apply", approval_token=preflight["approval_token"])
    assert result["created_products"] == 21 and result["created_sellers"] == 7
    batch = PreviewCatalogueBatch.objects.get(pk=release.BATCH)
    assert len(batch.evidence["products"]) == 21
    anchor.refresh_from_db()
    merchant.refresh_from_db()
    assert (anchor.pk, anchor.stock, anchor.price_kobo, anchor.merchant_id, anchor.version) == (1, 8, 125000, 1, 2)
    assert merchant.name == "STAGING TEST merchant" and merchant.owner_id == user.pk
    assert snapshots() == previous_history
    assert default_storage.exists(original["image"])
    assert command(assets, mode="apply", approval_token=preflight["approval_token"])["writes"] == 0
    assert command(assets, mode="verify")["registered_products"] == 22
    c = APIClient()
    for domain in ("eats", "care"):
        assert c.get(f"/api/v1/campuses/{release.CAMPUS}/products/?domain={domain}").json()["count"] == 11
    demo = Product.objects.exclude(pk=1).first()
    history(user, campus, demo.merchant, demo)
    previous_history = snapshots()
    demo.stock -= 1
    demo.version += 1
    demo.save(update_fields=["stock", "version"])
    rollback = command(assets, prepare_rollback=True)
    assert rollback["state"] == "rollback-ready"
    assert command(assets, mode="rollback", approval_token=rollback["approval_token"])["hidden_products"] == 21
    anchor.refresh_from_db()
    demo.refresh_from_db()
    assert release.display(anchor) == original and anchor.stock == 8 and anchor.version == 3
    assert not demo.active and demo.version == 3 and demo.stock > 0
    assert snapshots() == previous_history and Product.objects.count() == 22
    assert c.get(f"/api/v1/campuses/{release.CAMPUS}/products/").json()["count"] == 1
    assert c.get(f"/api/v1/campuses/{release.CAMPUS}/merchants/").json()["count"] == 1
    assert command(assets, mode="apply", approval_token=preflight["approval_token"])["state"] == "retired"
    assert command(assets, mode="rollback", approval_token=rollback["approval_token"])["writes"] == 0


def test_stale_plan_and_storage_interruption_do_not_publish(rehearsal, monkeypatch):
    assets, _, _, anchor, user = rehearsal
    preflight = command(assets)
    with pytest.raises(CommandError, match="approval token"):
        command(assets, mode="apply", approval_token="bad")
    anchor.stock -= 1
    anchor.version += 1
    anchor.save(update_fields=["stock", "version"])
    with pytest.raises(CommandError, match="approval token"):
        command(assets, mode="apply", approval_token=preflight["approval_token"])
    current = command(assets)
    original = default_storage.save
    def interrupt(path, data):
        if "beef-suya" in path:
            raise OSError("test fixture interruption")
        return original(path, data)
    with monkeypatch.context() as ctx:
        ctx.setattr(default_storage, "save", interrupt)
        with pytest.raises(CommandError, match="Could not save"):
            command(assets, mode="apply", approval_token=current["approval_token"])
    assert Product.objects.count() == 1 and Merchant.objects.count() == 1
    assert not PreviewCatalogueBatch.objects.exists()
    assert get_user_model().objects.count() == 1
    assert command(assets, mode="apply", approval_token=current["approval_token"])["created_products"] == 21
    assert Product.objects.count() == 22


def test_wrong_target_and_original_image_abort(rehearsal, monkeypatch):
    assets, _, _, anchor, _ = rehearsal
    with pytest.raises(CommandError, match="not|Not"):
        call_command("publish_phase8_demo_catalogue", revision=REVISION)
    monkeypatch.setattr(release, "OLD_IMAGE_SHA", "0" * 64)
    with pytest.raises(CommandError, match="image baseline"):
        command(assets)
    assert not PreviewCatalogueBatch.objects.exists() and Product.objects.count() == 1


def test_unregistered_product_or_existing_owner_are_not_adopted(rehearsal):
    assets, _, merchant, _, _ = rehearsal
    alien = Product.objects.create(merchant=merchant, name="Other item", category="care",
                                   price_kobo=900, stock=1, active=True)
    with pytest.raises(CommandError, match="one pre-existing"):
        command(assets)
    alien.active = False
    alien.save(update_fields=["active"])
    get_user_model().objects.create_user(username=release.OWNER)
    with pytest.raises(CommandError, match="sentinel"):
        command(assets)
    assert not PreviewCatalogueBatch.objects.exists()


def test_competing_writer_times_out_without_modifying_catalogue(rehearsal, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import close_old_connections, connection, transaction

    assets, _, _, anchor, _ = rehearsal
    preflight = command(assets)
    ready, done = Event(), Event()

    def hold_anchor():
        try:
            with transaction.atomic():
                Product.objects.select_for_update().get(pk=anchor.pk)
                ready.set()
                assert done.wait(8)
        finally:
            connection.close()
            close_old_connections()

    monkeypatch.setattr(release, "LOCK_TIMEOUT", "100ms")
    with ThreadPoolExecutor(max_workers=1) as pool:
        writer = pool.submit(hold_anchor)
        try:
            assert ready.wait(5)
            with pytest.raises(CommandError, match="lock timed out"):
                command(assets, mode="apply", approval_token=preflight["approval_token"])
            assert Product.objects.count() == 1 and not PreviewCatalogueBatch.objects.exists()
        finally:
            done.set()
        writer.result()
    assert command(assets, mode="apply", approval_token=preflight["approval_token"])["created_products"] == 21
