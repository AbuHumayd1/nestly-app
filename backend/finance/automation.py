"""Opt-in scheduled work. No actor, campus or scheduler is provisioned here."""
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from celery import shared_task
from campuses.models import Campus
from accounts.permissions import has_campus_role
from delivery.models import Delivery, Runner, DeliveryBatch
from delivery.services import assign_batch, transition, BUSY
from orders.services import Conflict
from .models import AutomationRun
from .services import generate_settlements


@transaction.atomic
def automatic_saver(actor, campus, now=None):
    campus = Campus.objects.select_for_update().get(pk=campus.pk, active=True)
    if not has_campus_role(actor, campus.pk, "operations"):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied()
    if not campus.internal_runner_allowed:
        return []
    now = now or timezone.now()
    rows = list(Delivery.objects.select_for_update(of=("self",)).filter(
        order__campus=campus, order__state="paid", order__payment__state="verified",
        order__delivery_quote__mode="saver", point__active=True, state="ready",
    ).exclude(order__refunds__state__in=["requested", "simulated"]).select_related(
        "order__merchant").order_by("updated_at", "pk"))
    groups = {}
    for row in rows:
        groups.setdefault(row.point_id, []).append(row)
    assigned = []
    for group in groups.values():
        while group:
            batch = group[:4]
            # A lone order waits at most ten minutes before singleton dispatch.
            if len(batch) == 1 and batch[0].updated_at > now-timedelta(minutes=10):
                break
            runners = Runner.objects.select_for_update().filter(
                campus=campus, verified=True, available=True, user__is_active=True
            ).order_by("pk")
            chosen = None
            for runner in runners:
                from extended.models import Gift
                if Gift.objects.filter(order_id__in=[d.order_id for d in batch],recipient_id=runner.user_id,state='accepted').exists():
                    continue
                if (has_campus_role(runner.user, campus.pk, "runner")
                    and all(runner.user_id not in (d.order.customer_id, d.order.merchant.owner_id) for d in batch)
                    and not Delivery.objects.filter(runner=runner, state__in=BUSY).exists()
                    and not DeliveryBatch.objects.filter(runner=runner, active=True).exists()):
                    chosen = runner
                    break
            if chosen is None:
                break
            if len(batch) > 1:
                assign_batch(actor, {d.pk:d.version for d in batch}, chosen.pk)
            else:
                d = batch[0]
                transition(actor, d.pk, "assign", d.version, chosen.pk, "Automatic Saver: maximum wait reached")
            assigned.extend(d.pk for d in batch)
            group = group[len(batch):]
    return assigned


@transaction.atomic
def _run_scoped(kind, campus_id, actor_id, now=None):
    now = now or timezone.now()
    local = timezone.localtime(now)
    campus = Campus.objects.select_for_update().get(pk=campus_id, active=True)
    actor = get_user_model().objects.get(pk=actor_id, is_active=True)
    if not has_campus_role(actor, campus.pk, "operations"):
        raise Conflict("Configured service actor lacks campus operations permission.")
    period = local.date()-timedelta(days=local.weekday()+1)
    key = str(period) if kind == "weekly" else local.strftime("%Y-%m-%dT%H:%M")
    run, _ = AutomationRun.objects.get_or_create(campus=campus, kind=kind, key=key, defaults={"actor":actor})
    if run.state == "completed":
        return run.pk
    if kind == "weekly":
        count = len(generate_settlements(actor, campus, period))
    elif kind == "saver":
        count = len(automatic_saver(actor, campus, now))
    else:
        raise Conflict("Unknown scheduled task.")
    run.state = "completed"
    run.attempts += 1
    run.last_error = ""
    run.result_count = count
    run.save(update_fields=["state", "result_count", "attempts", "last_error"])
    return run.pk


def run_scoped(kind,campus_id,actor_id,now=None):
    now=now or timezone.now()
    try:
        return _run_scoped(kind,campus_id,actor_id,now)
    except Exception as exc:
        local=timezone.localtime(now)
        period=local.date()-timedelta(days=local.weekday()+1)
        key=str(period) if kind=="weekly" else local.strftime("%Y-%m-%dT%H:%M")
        # Persist failure after work rollback, so exhausted retries remain visible.
        if Campus.objects.filter(pk=campus_id).exists() and get_user_model().objects.filter(pk=actor_id).exists():
            from django.db.models import F
            row,_=AutomationRun.objects.get_or_create(campus_id=campus_id,kind=kind,key=key,defaults={"actor_id":actor_id})
            AutomationRun.objects.filter(pk=row.pk).exclude(state="completed").update(state="failed",last_error=type(exc).__name__,attempts=F("attempts")+1)
        raise


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, retry_jitter=True, max_retries=3)
def run_finance_scope(self, kind, campus_id, actor_id, scheduled_at):
    from django.utils.dateparse import parse_datetime
    actors=getattr(settings,"NESTLY_FINANCE_SERVICE_ACTORS",{})
    configured={int(c):int(a) for c,a in actors.items()}
    if configured.get(campus_id)!=actor_id:
        raise Conflict("Scheduled campus actor is no longer configured.")
    now=parse_datetime(scheduled_at)
    if now is None or timezone.is_naive(now):
        raise Conflict("Scheduled execution requires an aware calendar slot.")
    return run_scoped(kind,campus_id,actor_id,now)


@shared_task
def scheduled_finance(kind):
    # Independent tasks/retries per campus; one failure cannot starve another campus.
    if kind not in ("weekly","saver"):
        raise Conflict("Unknown scheduled task.")
    slot=timezone.now().isoformat()
    return [run_finance_scope.delay(kind,int(campus),int(actor),slot).id
            for campus,actor in getattr(settings,"NESTLY_FINANCE_SERVICE_ACTORS",{}).items()]
