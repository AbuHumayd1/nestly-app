"""Offline/one-shot staging maintenance only; never exposed as an HTTP endpoint."""
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.core.cache import caches
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from campuses.models import Campus
from marketplace.media import sanitize_image
from marketplace.models import Merchant, PreviewCatalogueBatch, Product

BATCH = "nestly-phase8-demo-v1"
OWNER = "nestly_internal_demo_catalogue_phase8_v1"
CAMPUS = "staging-acceptance"
SERVICE = "srv-publication-disabled"
HOST = "backend.invalid"
OLD_IMAGE_SHA = "440ef7002d045ed87e07338c13e6a9307215c8949a9fb1ff1d6b331ea0749623"
JOLLOF = "jollof-rice-fried-chicken-coleslaw"
JOLLOF_COPY = (
    "Nigerian jollof rice with fried chicken and creamy coleslaw. "
    "Preview listing only; no real purchase or payment. "
    "Photo: Umasoyee (CC BY 4.0; resized and recompressed). "
    "Source and licence: https://commons.wikimedia.org/?curid=202872723"
)
MEDIA_PREFIX = f"products/{BATCH}/"
RAW_PREFIX = f"{MEDIA_PREFIX}source/"
HEX = re.compile(r"[0-9a-f]{64}")
KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,70}")
LIMIT = 5 * 1024 * 1024
LOCK_TIMEOUT = "5s"


def require(condition, message):
    if not condition:
        raise CommandError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True).encode())


def read_blob(opener, key, label):
    try:
        with opener(key, "rb") as stream:
            data = stream.read(LIMIT + 1)
    except Exception:
        # Never include storage errors, signed URLs, credentials or absolute paths.
        raise CommandError(f"Cannot read {label}.") from None
    require(0 < len(data) <= LIMIT, f"Invalid file size for {label}.")
    return data


def validate_manifest():
    source = Path(__file__).resolve().parents[2] / "data" / "phase8-demo-catalogue.json"
    raw = source.read_bytes()
    document = json.loads(raw)
    merchants = {r["key"]: r["name"] for r in document["merchants"]}
    rows = document["products"]
    keys = {r["key"] for r in rows}
    require(len(merchants) == len(document["merchants"]) == 7, "Expected seven unique sellers.")
    require(len(set(merchants.values())) == 7, "Expected seven distinct seller labels.")
    require(len(keys) == len(rows) == 22 and JOLLOF in keys, "Expected 22 unique products.")
    require(Counter(row["category"] for row in rows) == Counter(eats=11, care=5, essentials=5, academic=1),
            "Expected a balanced, separated catalogue.")
    for key, name in merchants.items():
        require(KEY.fullmatch(key) and 0 < len(name) <= 160, "Invalid seller manifest entry.")
    for r in rows:
        require(KEY.fullmatch(r["key"]) and r["merchant_key"] in merchants and 0 < len(r["name"]) <= 160,
                "Invalid product manifest identity.")
        require(type(r["price_kobo"]) is int and 0 < r["price_kobo"] <= 10_000_000,
                "Invalid seed price.")
        require(type(r["stock"]) is int and 0 < r["stock"] <= 100, "Invalid seed stock.")
        require(r["image_file"] == r["key"] + ".jpg", "Invalid manifest file name.")
        source_info(r)
        product_copy(r)
    require(next(r for r in rows if r["key"] == JOLLOF)["price_kobo"] == 125000, "Unexpected Jollof price.")
    return digest(raw), merchants, rows


def source_info(row):
    p = row["provenance"]
    if row["key"] == JOLLOF:
        checksum, filename = p["original_sha256"], "jollof-original.jpg"
    else:
        checksum, filename = p["local_sha256"], row["image_file"]
    require(HEX.fullmatch(checksum), "Invalid manifest asset checksum.")
    return checksum, filename


def product_copy(row):
    if row["key"] == JOLLOF:
        return JOLLOF_COPY
    p = row["provenance"]
    copy = (f'{row["description"]} Preview listing only; no real purchase or payment. '
            f'Photo: {p["author"]} ({p["license"]}). {p["changes"]} Re-encoded for preview storage. '
            f'Source: {p["source_url"]} Licence: {p["license_url"]}')
    require(len(copy) <= 2000, "Invalid credited product description length.")
    return copy


def read_assets(rows, assets_dir):
    photos = {}
    local = Path(assets_dir) if assets_dir else None
    for row in rows:
        key = row["key"]
        checksum, filename = source_info(row)
        if local:
            data = read_blob(open, local / filename, key)
        else:
            data = read_blob(default_storage.open, f"{RAW_PREFIX}{checksum}.jpg", key)
        require(digest(data) == checksum, f"Asset checksum mismatch: {key}.")
        try:
            sanitized = sanitize_image(ContentFile(data)).read()
        except ValidationError:
            raise CommandError(f"Image validation failed: {key}.") from None
        path = f"{MEDIA_PREFIX}{key}-{digest(sanitized)[:20]}.jpg"
        require(len(path) <= Product._meta.get_field("image").max_length, f"Image key too long for {key}.")
        photos[key] = (path, sanitized)
    return photos


def save_photos(photos):
    for key, (path, data) in photos.items():
        # Both reruns and interrupted attempts reuse only exact content-addressed bytes.
        try:
            if not default_storage.exists(path):
                require(default_storage.save(path, ContentFile(data)) == path,
                        f"Media object collision for {key}; refusing database write.")
        except CommandError:
            raise
        except Exception:
            raise CommandError(f"Could not save media for {key}; no catalogue rows were changed.") from None
        require(digest(read_blob(default_storage.open, path, key)) == digest(data),
                f"Published media checksum mismatch: {key}.")


def display(product):
    return {"name": product.name, "description": product.description, "image": product.image.name or ""}


def originals(campus, *, lock=False):
    merchants = Merchant.objects.select_for_update() if lock else Merchant.objects
    merchant = merchants.get(pk=1, campus=campus)
    products = Product.objects.select_for_update() if lock else Product.objects
    return merchant, products.get(pk=1, merchant=merchant)


def merchant_baseline(merchant):
    return {"id": merchant.pk, "name": merchant.name, "owner": merchant.owner_id,
            "active": merchant.active, "approved": merchant.approved, "campus": merchant.campus_id}


def anchor(campus, *, lock=False):
    merchant, product = originals(campus, lock=lock)
    require(merchant_baseline(merchant)["name"] == "STAGING TEST merchant"
            and merchant.approved and merchant.active, "Existing merchant baseline mismatch.")
    require(product.name == "STAGING TEST rice — synthetic" and product.category == Product.Category.EATS
            and product.price_kobo == 125000 and product.active and product.stock > 0,
            "Existing Jollof baseline mismatch; refuse to edit, move, replenish or duplicate product #1.")
    require(product.image and digest(read_blob(default_storage.open, product.image.name, "original Jollof"))
            == OLD_IMAGE_SHA, "Existing image baseline does not match.")
    return merchant, product


def protect_initial_scope(campus, merchants, rows):
    users = get_user_model().objects
    require(not users.filter(username=OWNER).exists(), "Reserved ownership sentinel already exists.")
    require(not Merchant.objects.filter(campus=campus, name__in=list(merchants.values())).exists(),
            "A fictional merchant label already exists in this campus; no name-based adoption.")
    require(not Product.objects.filter(merchant__campus=campus, name__in=[r["name"] for r in rows]).exists(),
            "A proposed product label already exists in this campus; require explicit review.")
    available = Product.objects.filter(merchant__campus=campus, merchant__approved=True,
                                       merchant__active=True, active=True, stock__gt=0)
    require(list(available.order_by("pk").values_list("pk", flat=True)[:2]) == [1],
            "Expected exactly one pre-existing public product; refuse this exact 22-product changeset.")


def environment(options):
    require(connection.vendor == "postgresql", "PostgreSQL is required.")
    revision = options["revision"]
    require(re.fullmatch(r"[a-f0-9]{40}", revision), "Pass the full approved revision.")
    db = connection.settings_dict
    if options["local_rehearsal"]:
        require(not os.getenv("RENDER") and not os.getenv("RENDER_SERVICE_ID")
                and db["HOST"] in ("127.0.0.1", "localhost", "::1")
                and db["NAME"].startswith(("test_", "nestly_pr22_rehearsal"))
                and not os.getenv("R2_BUCKET_NAME")
                and settings.STORAGES["default"]["BACKEND"] == "django.core.files.storage.FileSystemStorage"
                and bool(options["asset_dir"]), "Rehearsal requires loopback test PostgreSQL and filesystem assets.")
    else:
        require(os.getenv("RENDER") == "true" and os.getenv("RENDER_SERVICE_ID") == SERVICE
                and os.getenv("RENDER_EXTERNAL_HOSTNAME") == HOST
                and os.getenv("RENDER_GIT_COMMIT") == revision and os.getenv("STAGING_ACCESS_ENABLED") == "1",
                "Not the exact approved Nestly Render staging revision.")
        require(db["NAME"] == "nestly" and bool(options["db_host"])
                and db["HOST"] == options["db_host"] and re.fullmatch(r"dpg-[a-z0-9]+-a", db["HOST"]),
                "Not the verified internal Nestly staging database host.")
        require(options["bucket"] and os.getenv("R2_BUCKET_NAME") == options["bucket"]
                and isinstance(settings.STORAGES.get("default", {}).get("OPTIONS"), dict)
                and settings.STORAGES["default"]["OPTIONS"].get("file_overwrite") is False
                and not options["asset_dir"],
                "Not the verified non-overwriting Nestly R2 configuration.")
    with connection.cursor() as cur:
        cur.execute("SELECT current_database()")
        require(cur.fetchone()[0] == db["NAME"], "Connected database identity mismatch.")
    return str(db["NAME"])


class Command(BaseCommand):
    help = "Safely preflight, verify, publish or retire the exact Nestly phase 8 staging catalogue."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=("preflight", "apply", "verify", "rollback"), default="preflight")
        parser.add_argument("--prepare-rollback", action="store_true")
        parser.add_argument("--revision", required=True)
        parser.add_argument("--approval-token")
        parser.add_argument("--db-host")
        parser.add_argument("--bucket")
        parser.add_argument("--asset-dir")
        parser.add_argument("--local-rehearsal", action="store_true")

    def handle(self, *args, **options):
        mode = options["mode"]
        require(not options["prepare_rollback"] or mode == "preflight",
                "--prepare-rollback is only valid in preflight mode.")
        manifest, merchants, rows = validate_manifest()
        try:
            database = environment(options)
            report = self.execute_batch(options, database, manifest, merchants, rows)
        except (Campus.DoesNotExist, Merchant.DoesNotExist, Product.DoesNotExist,
                get_user_model().DoesNotExist):
            raise CommandError("A required staging or registered demo record was not found.") from None
        except DatabaseError as exc:
            if getattr(exc.__cause__, "sqlstate", None) == "55P03":
                raise CommandError("Catalogue maintenance lock timed out; verify state before retrying.") from None
            raise CommandError("Catalogue database operation failed; verify state before retrying.") from None
        self.stdout.write(json.dumps(report, sort_keys=True))

    def execute_batch(self, options, database, manifest, merchants, rows):
        mode = options["mode"]
        revision = options["revision"]
        writable = mode in ("apply", "rollback")
        with transaction.atomic():
            if writable:
                # Only mutating runs acquire locks. Preflight and verify execute in an
                # enforced read-only transaction; preview cannot write DB or media.
                with connection.cursor() as cur:
                    cur.execute("SELECT set_config('lock_timeout', %s, true)", [LOCK_TIMEOUT])
                    cur.execute("SELECT pg_advisory_xact_lock(%s)", [654220008])
            else:
                with connection.cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
            campuses = Campus.objects.select_for_update() if writable else Campus.objects
            campus = campuses.get(slug=CAMPUS, active=True)
            batch = PreviewCatalogueBatch.objects.filter(pk=BATCH).first()
            base = {"batch": BATCH, "campus": CAMPUS, "manifest": manifest, "revision": revision}
            if batch:
                require(batch.evidence["manifest"] == manifest, "Different manifest registered; review a new release.")
                if batch.rolled_back_at is not None:
                    require(not options["prepare_rollback"], "This batch is already permanently retired.")
                    return {**base, "state": "retired", "writes": 0}
                product, ids = self.current_batch(batch, campus, lock=writable)
                if mode == "rollback" or options["prepare_rollback"]:
                    token = fingerprint([base, database, batch.evidence, "retire"])
                    if mode == "preflight":
                        return {**base, "state": "rollback-ready", "approval_token": token, "writes": 0}
                    require(options["approval_token"] == token, "Retirement approval token is missing or stale.")
                    hidden_sellers = self.retire(batch, product, ids)
                    transaction.on_commit(caches["public_catalogue"].clear)
                    return {**base, "state": "retired", "hidden_products": 21,
                            "restored_products": 1, "hidden_sellers": hidden_sellers}
                require(mode != "apply" or batch.evidence["revision"] == revision,
                        "Different revision already recorded; verify without reapplying.")
                visible = Product.objects.filter(pk__in=ids + [1], merchant__approved=True,
                                                 merchant__active=True, active=True, stock__gt=0)
                if mode == "verify":
                    for key, (path, checksum) in batch.evidence["images"].items():
                        require(digest(read_blob(default_storage.open, path, key)) == checksum,
                                f"Published media checksum mismatch: {key}.")
                return {**base, "state": "published", "writes": 0, "registered_products": 22,
                        "in_stock": visible.count(), "eats_in_stock": visible.filter(category=Product.Category.EATS).count(),
                        "care_in_stock": visible.exclude(category=Product.Category.EATS).count()}
            require(mode != "rollback" and not options["prepare_rollback"], "No applied batch to retire.")
            if mode == "verify":
                return {**base, "state": "not-published", "writes": 0}
            merchant, product = anchor(campus, lock=writable)
            protect_initial_scope(campus, merchants, rows)
            photos = read_assets(rows, options["asset_dir"])
            token = fingerprint([base, database, merchant_baseline(merchant), display(product),
                                 product.version, product.stock, {k: v[0] for k, v in photos.items()}])
            if mode == "preflight":
                return {**base, "state": "publication-ready", "approval_token": token, "writes": 0,
                        "products_to_update": 1, "products_to_create": 21, "sellers_to_create": 7,
                        "eats_products": 11, "care_products": 11}
            require(options["approval_token"] == token, "Publication approval token is missing or stale.")
            save_photos(photos)
            self.publish(base, campus, merchant, product, merchants, rows, photos)
            transaction.on_commit(caches["public_catalogue"].clear)
            return {**base, "state": "published", "updated_products": 1, "created_products": 21, "created_sellers": 7}

    def publish(self, base, campus, merchant, product, merchants, rows, photos):
        users = get_user_model()
        owner = users(username=OWNER, is_active=False, is_staff=False, is_superuser=False)
        owner.set_unusable_password()
        owner.save(force_insert=True)
        seller_rows = {k: Merchant.objects.create(campus=campus, owner=owner, name=v,
                                                  approved=True, active=True, featured=False)
                       for k, v in merchants.items()}
        before = display(product)
        new_products = {}
        for row in rows:
            key = row["key"]
            new = {"name": row["name"], "description": product_copy(row), "image": photos[key][0]}
            if key == JOLLOF:
                for field, value in new.items():
                    setattr(product, field, value)
                product.version += 1
                product.save(update_fields=[*new, "version"])
            else:
                created = Product.objects.create(
                    merchant=seller_rows[row["merchant_key"]], category=row["category"],
                    price_kobo=row["price_kobo"], stock=row["stock"], active=True, **new)
                new_products[key] = {"pk": created.pk, "merchant": created.merchant_id,
                                     "category": created.category}
        PreviewCatalogueBatch.objects.create(
            key=BATCH, evidence={**base, "original_merchant": merchant_baseline(merchant), "original": before,
                                "published": display(product), "owner": owner.pk, "products": new_products,
                                "sellers": {key: row.pk for key, row in seller_rows.items()},
                                "images": {key: [path, digest(data)] for key, (path, data) in photos.items()}})

    def current_batch(self, batch, campus, *, lock):
        ev = batch.evidence
        merchant, product = originals(campus, lock=lock)
        require(merchant_baseline(merchant) == ev["original_merchant"], "Preserved merchant identity has drifted.")
        require(product.category == Product.Category.EATS and product.price_kobo == 125000
                and display(product) == ev["published"], "Adopted product display or category has drifted.")
        owner = get_user_model().objects.get(pk=ev["owner"], username=OWNER)
        require(not owner.is_active and not owner.is_staff and not owner.is_superuser
                and not owner.has_usable_password() and not owner.role_assignments.exists()
                and not owner.groups.exists() and not owner.user_permissions.exists(),
                "Demo ownership identity is no longer isolated.")
        rows = ev["products"]
        ids = sorted(item["pk"] for item in rows.values())
        sellers = list(ev["sellers"].values())
        require(len(ids) == len(set(ids)) == 21 and 1 not in ids and len(set(sellers)) == 7,
                "Invalid private demo registry.")
        require(set(Merchant.objects.filter(pk__in=sellers, campus=campus, owner=owner)
                    .values_list("pk", flat=True)) == set(sellers), "Registered seller ownership has drifted.")
        products = Product.objects.filter(pk__in=ids).order_by("pk")
        if lock:
            products = products.select_for_update()
        actual = {p.pk: (p.merchant_id, p.category, p.image.name) for p in products}
        require(len(actual) == 21 and all(
            pk in actual and actual[pk][:2] == (item["merchant"], item["category"])
            and actual[pk][2] == ev["images"][key][0]
            for key, item in rows.items() for pk in [item["pk"]]
        ), "Registered catalogue identity or media marker drifted.")
        return product, ids

    def retire(self, batch, product, ids):
        ev = batch.evidence
        old = ev["original"]
        require(old["image"] and digest(read_blob(default_storage.open, old["image"], "original Jollof"))
                == OLD_IMAGE_SHA, "Original media unavailable; cannot fully revert automatically.")
        for field, value in old.items():
            setattr(product, field, value)
        product.version += 1
        product.save(update_fields=[*old, "version"])
        # Preserve seller IDs and labels for existing/in-flight orders. Scoped
        # merchant endpoints require an owner role, which the sentinel never has.
        for row in Product.objects.filter(pk__in=ids, active=True).only("pk", "active", "version"):
            row.active = False
            row.version += 1
            row.save(update_fields=["active", "version"])
        from extended.models import Bundle
        hidden_sellers = 0
        for seller in Merchant.objects.select_for_update().filter(pk__in=ev["sellers"].values()):
            if (Product.objects.filter(merchant=seller).exclude(pk__in=ids).exists()
                    or Bundle.objects.filter(merchant=seller, active=True).exists()):
                # Do not hide unrelated catalogue rows or active offers.
                continue
            if seller.active:
                seller.active = False
                seller.save(update_fields=["active"])
                hidden_sellers += 1
        batch.rolled_back_at = timezone.now()
        batch.save(update_fields=["rolled_back_at"])
        return hidden_sellers
