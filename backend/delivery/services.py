from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from accounts.permissions import has_campus_role
from orders.models import Order
from orders.services import Conflict
from campuses.models import CollectionPoint
from .models import Delivery,DeliveryEvent,Runner,DeliveryBatch

BUSY=["assigned","accepted","picked_up","exception"]

@transaction.atomic
def request_delivery(user,order_id,point_id):
    order=get_object_or_404(Order.objects.select_for_update(),pk=order_id,customer=user)
    if not has_campus_role(user,order.campus_id,"customer"):
        raise PermissionDenied()
    if order.refunds.filter(state__in=["requested","simulated"]).exists():
        raise Conflict("Order is under refund review or refunded.")
    if order.state!="paid" or order.payment.state!="verified":
        raise Conflict("Verified payment required.")
    if not order.campus.internal_runner_allowed:
        raise Conflict("Internal delivery is not enabled for this campus.")
    point=get_object_or_404(CollectionPoint,pk=point_id,campus_id=order.campus_id,active=True)
    from finance.models import DeliveryQuote, Tariff
    quote=DeliveryQuote.objects.filter(order=order).first()
    if quote and quote.point_id!=point.pk:
        raise Conflict("Use the collection point included in checkout.")
    if not quote and Tariff.objects.filter(campus_id=order.campus_id,enabled=True).exists():
        raise Conflict("This campus requires delivery pricing at checkout.")
    delivery,created=Delivery.objects.get_or_create(order=order,defaults={"point":point})
    if delivery.point_id!=point.pk:
        raise Conflict("Delivery already requested for another point.")
    if created:
        DeliveryEvent.objects.create(delivery=delivery,actor=user,action="request",state=delivery.state)
    return delivery,created

@transaction.atomic
def transition(user,delivery_id,action,version,runner_id=None,note=""):
    d=get_object_or_404(Delivery.objects.select_for_update(of=("self",)).select_related("order__merchant","order__campus"),pk=delivery_id)
    o=d.order
    campus=o.campus_id
    operations=has_campus_role(user,campus,"operations")
    merchant=o.merchant.owner_id==user.pk and has_campus_role(user,campus,"merchant")
    from extended.models import Gift
    gift_recipient=Gift.objects.filter(order=o,recipient=user,state='accepted').exists()
    customer=(o.customer_id==user.pk or gift_recipient) and has_campus_role(user,campus,"customer")
    if action=='confirm' and Gift.objects.filter(order=o,state='accepted').exists():
        customer=bool(gift_recipient and has_campus_role(user,campus,'customer'))
    runner=d.runner_id and d.runner.user_id==user.pk and has_campus_role(user,campus,"runner")
    if not (operations or merchant or customer or runner):
        raise PermissionDenied()
    if o.refunds.filter(state__in=["requested","simulated"]).exists():
        raise Conflict("Delivery is suspended during refund review or after refund.")
    if action in ('assign','accept','pickup','confirm') and o.support_cases.filter(kind='incident',state='open').exists():
        raise Conflict('Delivery paused until campus operations resolves the incident.')
    if version!=d.version:
        raise Conflict("Refresh delivery before updating.")
    if not o.campus.internal_runner_allowed and action in ("assign","accept","pickup"):
        raise Conflict("Campus delivery suspended.")
    rules={
        "prepare":("requested","preparing",merchant),
        "ready":("preparing","ready",merchant),
        "assign":("ready","assigned",operations),
        "accept":("assigned","accepted",runner),
        "reject":("assigned","ready",runner),
        "unassign":("assigned","ready",operations),
        "pickup":("accepted","picked_up",runner),
        "confirm":("picked_up","delivered",customer),
        "report":("picked_up","exception",runner or customer or operations),
        "resolve":("exception","picked_up",operations),
        "cancel":("requested","cancelled",customer or operations),
    }
    if action not in rules:
        raise ValidationError("Unknown delivery action.")
    before,after,allowed=rules[action]
    if not allowed:
        raise PermissionDenied()
    if d.state!=before:
        raise Conflict("Invalid delivery transition.")
    if action=="cancel":
        raise Conflict("Request a refund for a paid order instead of cancelling delivery.")
    if action in ("report","resolve") and not note.strip():
        raise ValidationError("An exception note is required.")
    if action=="assign":
        if not d.point.active:
            raise Conflict("Collection point is inactive.")
        from finance.models import DeliveryQuote
        from django.utils import timezone
        from datetime import timedelta
        quote=DeliveryQuote.objects.filter(order=o).first()
        if quote and quote.scheduled_for and quote.scheduled_for>timezone.now()+timedelta(minutes=30):
            raise Conflict("Scheduled dispatch window has not opened.")
        if runner_id is None:
            raise ValidationError("Runner required.")
        candidate=get_object_or_404(Runner.objects.select_for_update(),pk=runner_id,campus_id=campus,verified=True,available=True,user__is_active=True)
        if candidate.user_id in (o.customer_id,o.merchant.owner_id):
            raise Conflict("Runner must be independent of this order.")
        if Gift.objects.filter(order=o,recipient_id=candidate.user_id,state='accepted').exists():
            raise Conflict('Runner must be independent of the gift recipient.')
        if not has_campus_role(candidate.user,campus,"runner") or Delivery.objects.filter(runner=candidate,state__in=BUSY).exists() or DeliveryBatch.objects.filter(runner=candidate,active=True).exists():
            raise Conflict("Runner unavailable.")
        d.runner=candidate
    if action in ("accept","pickup"):
        current=get_object_or_404(Runner.objects.select_for_update(),pk=d.runner_id)
        if not current.verified or not current.available:
            raise Conflict("Runner no longer eligible.")
    old_batch=d.batch_id
    if action in ("reject","unassign"):
        d.runner=None
        d.batch=None
    if action=="confirm" and d.runner.user_id==user.pk:
        raise PermissionDenied()
    d.state=after
    d.version+=1
    d.save()
    DeliveryEvent.objects.create(delivery=d,actor=user,action=action,state=after,note=note)
    if action=="confirm":
        from finance.services import accrue
        accrue(d)
    if old_batch and action in ("confirm","reject","unassign"):
        batch=DeliveryBatch.objects.select_for_update().get(pk=old_batch)
        if not Delivery.objects.filter(batch=batch,state__in=BUSY).exists():
            batch.active=False
            batch.save(update_fields=["active"])
    return d

@transaction.atomic
def assign_batch(user,versions,runner_id):
    from finance.models import DeliveryQuote
    ids=sorted(versions)
    if not 2<=len(ids)<=4:
        raise ValidationError("Select two to four Saver deliveries.")
    rows=list(Delivery.objects.select_for_update(of=("self",)).select_related("order__merchant","order__campus").filter(pk__in=ids).order_by("pk"))
    if len(rows)!=len(ids):
        raise Conflict("Delivery unavailable.")
    campus=rows[0].order.campus
    if not has_campus_role(user,campus.pk,"operations"):
        raise PermissionDenied()
    if not campus.internal_runner_allowed or not rows[0].point.active or any(d.order.campus_id!=campus.pk or d.point_id!=rows[0].point_id or d.state!="ready" or d.version!=versions[d.pk] for d in rows):
        raise Conflict("Batch requires current ready deliveries at one campus collection point.")
    from finance.models import Refund
    if Refund.objects.filter(order_id__in=[d.order_id for d in rows],state__in=["requested","simulated"]).exists():
        raise Conflict("Batch contains an order under refund review.")
    if DeliveryQuote.objects.filter(order_id__in=[d.order_id for d in rows],mode="saver").count()!=len(rows):
        raise Conflict("Only Saver orders may be grouped.")
    from experience.models import SupportCase
    if SupportCase.objects.filter(order_id__in=[d.order_id for d in rows],kind='incident',state='open').exists():
        raise Conflict('Batch contains an unresolved incident.')
    runner=get_object_or_404(Runner.objects.select_for_update(),pk=runner_id,campus=campus,verified=True,available=True,user__is_active=True)
    if not has_campus_role(runner.user,campus.pk,"runner") or Delivery.objects.filter(runner=runner,state__in=BUSY).exists() or DeliveryBatch.objects.filter(runner=runner,active=True).exists():
        raise Conflict("Runner unavailable.")
    if any(runner.user_id in (d.order.customer_id,d.order.merchant.owner_id) for d in rows):
        raise Conflict("Runner must be independent of all orders.")
    from extended.models import Gift
    if Gift.objects.filter(order_id__in=[d.order_id for d in rows],recipient_id=runner.user_id,state='accepted').exists():
        raise Conflict('Runner must be independent of gift recipients.')
    batch=DeliveryBatch.objects.create(runner=runner,point_id=rows[0].point_id)
    for d in rows:
        d.runner=runner
        d.batch=batch
        d.state="assigned"
        d.version+=1
        d.save()
        DeliveryEvent.objects.create(delivery=d,actor=user,action="batch_assign",state=d.state,note=f"Batch {batch.pk}")
    return batch
