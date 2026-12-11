from django.db import transaction
from django.db.models import F,Case,When,Value,IntegerField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from accounts.permissions import has_campus_role
from orders.models import Order
from orders.services import Conflict
from delivery.models import Delivery,DeliveryEvent
from marketplace.models import Product
from marketplace.cache import invalidate_public_catalogue
from .models import Refund,Earning
from .ledger import refund_simulated
from campuses.models import Campus
from django.db.models import Sum

def lock_order(order_id):
    campus_id=get_object_or_404(Order,pk=order_id).campus_id
    Campus.objects.select_for_update().get(pk=campus_id)
    # Delivery transitions lock the delivery first. Refund review uses the same order.
    delivery=Delivery.objects.select_for_update().filter(order_id=order_id).first()
    order=get_object_or_404(Order.objects.select_for_update(of=("self",)).select_related("payment"),pk=order_id)
    if delivery is None:
        delivery=Delivery.objects.select_for_update().filter(order=order).first()
    return order,delivery

def eligible(order,delivery):
    if order.state!="paid" or order.payment.state!="verified" or order.payment.currency!="NGN" or order.payment.amount_kobo!=order.total_kobo:
        raise Conflict("A matching verified payment is required.")
    if delivery is not None and delivery.state not in ("requested","cancelled","exception","delivered"):
        raise Conflict("Resolve active delivery before refund review.")

@transaction.atomic
def request_refund(actor,order_id,key,reason,amount=None):
    order,delivery=lock_order(order_id)
    customer=actor.pk==order.customer_id and has_campus_role(actor,order.campus_id,"customer")
    if not customer and not has_campus_role(actor,order.campus_id,"operations"):
        raise PermissionDenied()
    reason=reason.strip()
    if not reason or len(reason)>300:
        raise ValidationError("Provide a reason of up to 300 characters.")
    amount=order.total_kobo if amount is None else amount
    if isinstance(amount,bool) or not isinstance(amount,int) or amount<=0:
        raise ValidationError("Refund amount must be positive integer kobo.")
    existing=Refund.objects.filter(order=order,key=key).first()
    if existing:
        if existing.reason!=reason or existing.requested_by_id!=actor.pk or existing.amount_kobo!=amount:
            raise Conflict("Refund key already used.")
        return existing
    eligible(order,delivery)
    reserved=Refund.objects.filter(order=order,state__in=["requested","simulated"]).aggregate(n=Sum("amount_kobo",default=0))["n"]
    if reserved+amount>order.total_kobo:
        raise Conflict("Requested and completed refunds exceed the verified payment.")
    return Refund.objects.create(order=order,key=key,reason=reason,amount_kobo=amount,requested_by=actor)

@transaction.atomic
def review_refund(actor,pk,action,policy_note="",stock_decision="retain",allocations=None):
    existing=get_object_or_404(Refund,pk=pk)
    order,delivery=lock_order(existing.order_id)
    refund=Refund.objects.select_for_update().get(pk=pk)
    related=[refund.requested_by_id,order.customer_id,order.merchant.owner_id,order.payment.payer_id]
    if delivery and delivery.runner_id:related.append(delivery.runner.user_id)
    if not has_campus_role(actor,order.campus_id,"operations") or actor.pk in related:
        raise PermissionDenied("Independent operations reviewer required.")
    if action not in ("simulate","reject"):
        raise ValidationError("Unknown refund action.")
    target="simulated" if action=="simulate" else "rejected"
    if refund.state==target:
        return refund
    if refund.state!="requested":
        raise Conflict("Refund already reviewed.")
    if action=="simulate":
        eligible(order,delivery)
        if not policy_note.strip() or len(policy_note)>300 or stock_decision not in ("retain","restock"):
            raise ValidationError("Record the reviewed policy and stock disposition.")
        refund.policy_note=policy_note.strip()
        refund.stock_decision=stock_decision
        earning=Earning.objects.filter(order=order).first()
        if earning:
            values=allocations or {}
            if set(values)!={"merchant","runner","platform"} or any(isinstance(v,bool) or not isinstance(v,int) or v<0 for v in values.values()) or sum(values.values())!=refund.amount_kobo:
                raise ValidationError("Provide reviewed merchant, runner and platform reversal amounts totalling the refund.")
            prior=Refund.objects.filter(order=order,state="simulated")
            for kind,amount in values.items():
                field=kind+"_kobo"
                used=prior.aggregate(n=Sum(field,default=0))["n"]
                if used+amount>getattr(earning,field):
                    raise Conflict("Reversal exceeds the original earning allocation.")
                setattr(refund,field,amount)
                if kind!="platform":
                    from .models import SettlementItem
                    setattr(refund,kind+"_recovery",SettlementItem.objects.filter(earning=earning,kind=kind).exists())
        if stock_decision=="restock":
            if delivery is None or delivery.state not in ("requested","cancelled") or refund.amount_kobo!=order.total_kobo or order.refunds.filter(state="simulated").exists():
                raise Conflict("Only a full unprepared refund can restore stock.")
            lines=list(order.lines.order_by("product_id"))
            products=list(Product.objects.select_for_update().filter(pk__in=[l.product_id for l in lines]).order_by("pk"))
            Product.objects.filter(pk__in=[l.product_id for l in lines]).update(stock=F("stock")+Case(*[When(pk=l.product_id,then=Value(l.quantity)) for l in lines],output_field=IntegerField()),version=F("version")+1)
            if any(p.stock==0 for p in products):
                invalidate_public_catalogue()
        refund.order=order
        refund_simulated(refund)
        if delivery is not None and delivery.state!="delivered":
            delivery.state="cancelled"
            delivery.version+=1
            delivery.save(update_fields=["state","version","updated_at"])
        if delivery is not None:
            DeliveryEvent.objects.create(delivery=delivery,actor=actor,action="refund",state=delivery.state,note=refund.policy_note)
        from .community import reverse_activity
        reverse_activity(order)
    refund.state=target
    refund.reviewed_by=actor
    refund.reviewed_at=timezone.now()
    refund.save(update_fields=["state","reviewed_by","reviewed_at","policy_note","stock_decision","merchant_kobo","runner_kobo","platform_kobo","merchant_recovery","runner_recovery"])
    return refund
