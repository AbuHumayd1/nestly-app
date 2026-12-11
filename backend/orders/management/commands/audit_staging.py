"""Inventory-only staging audit. Never certifies synthetic provenance."""
import json
import os

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import DEFAULT_DB_ALIAS, connections, transaction


class Command(BaseCommand):
    help = "Read-only aggregate staging inventory; no identities, values or secrets."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--expected-render-service-id")

    def handle(self, *args, **options):
        if os.getenv("STAGING_ACCESS_ENABLED") != "1":
            raise CommandError("Protected staging is required.")
        service_id = os.getenv("RENDER_SERVICE_ID")
        expected_service = options["expected_render_service_id"]
        if os.getenv("RENDER") or service_id or expected_service:
            if (not service_id or not expected_service or service_id != expected_service
                    or os.getenv("IS_PULL_REQUEST") == "true"):
                raise CommandError("The confirmed Render staging service is required.")
        alias = DEFAULT_DB_ALIAS
        connection = connections[alias]
        if connection.vendor != "postgresql":
            raise CommandError("PostgreSQL read-only transaction is required.")
        try:
            independent = not connection.in_atomic_block and connection.get_autocommit()
        except Exception:
            raise CommandError("Staging inventory failed; details suppressed.") from None
        if not independent:
            raise CommandError("An independent audit transaction is required.")
        try:
            with transaction.atomic(using=alias, durable=True):
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                    cursor.execute("SET LOCAL statement_timeout = '15s'")
                counts = {}
                for label in ("accounts", "campuses", "marketplace", "orders",
                              "delivery", "finance", "extended", "sessions", "admin"):
                    for model in apps.get_app_config(label).get_models():
                        if model._meta.proxy or not model._meta.managed:
                            continue
                        counts[model._meta.label] = model._base_manager.using(alias).count()
                user = apps.get_model("accounts", "User")
                roles = apps.get_model("accounts", "RoleAssignment")
                privileged = {
                    "staff": user.objects.using(alias).filter(is_staff=True).count(),
                    "superusers": user.objects.using(alias).filter(is_superuser=True).count(),
                    "active_operations_assignments": roles.objects.using(alias).filter(
                        role="operations", user__is_active=True).count(),
                }
                products = apps.get_model("marketplace", "Product")
                images = products.objects.using(alias).exclude(image="").count()
                report = {
                    "status": "REVIEW_REQUIRED",
                    "counts": counts,
                    "privileged": privileged,
                    "product_image_references": images,
                    "provenance_certified": False,
                    "public_media_certified": False,
                    "credential_hygiene_certified": False,
                    "effective_payment_configuration_certified": False,
                }
                transaction.set_rollback(True, using=alias)
        except Exception:
            raise CommandError("Staging inventory failed; details suppressed.") from None
        self.stdout.write(json.dumps(report, sort_keys=True))
