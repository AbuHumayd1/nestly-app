from datetime import timedelta
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from accounts.permissions import has_campus_role
from campuses.models import Campus,CollectionPoint
from orders.services import Conflict
from .models import Tariff,DeliveryQuote,Earning,Settlement,SettlementItem

def price(campus,mode,point_id,goods,scheduled_for=None):
    if not campus.internal_runner_allowed:
        raise Conflict("Campus delivery disabled.")
    point=get_object_or_404(CollectionPoint,pk=point_id,campus=campus,active=True)
    tariff=get_object_or_404(Tariff,campus=campus,mode=mode,enabled=True)
    if mode=="scheduled":
        now=timezone.now()
        if not scheduled_for or not now+timedelta(minutes=30)<=scheduled_for<=now+timedelta(days=7):
            raise ValidationError("Choose a time between 30 minutes and seven days ahead.")
    elif scheduled_for:
        raise ValidationError("Scheduled time applies only to scheduled delivery.")
    return dict(point=point,mode=mode,scheduled_for=scheduled_for,goods_kobo=goods,fee_kobo=tariff.fee_kobo,runner_kobo=tariff.runner_kobo,commission_kobo=goods*tariff.commission_bps//10000)

def accrue(delivery):
    # Caller holds the delivery lock and commits this together with receipt confirmation.
    quote=DeliveryQuote.objects.filter(order=delivery.order).first()
    if not quote:
        return
    order=delivery.order
    if delivery.state!="delivered" or order.state!="paid" or order.payment.state!="verified" or order.payment.amount_kobo!=order.total_kobo or order.total_kobo!=quote.goods_kobo+quote.fee_kobo:
        raise Conflict("Financial record does not match verified order.")
    earning,_=Earning.objects.get_or_create(order=order,defaults=dict(runner=delivery.runner,merchant_kobo=quote.goods_kobo-quote.commission_kobo,runner_kobo=quote.runner_kobo,platform_kobo=quote.commission_kobo+quote.fee_kobo-quote.runner_kobo,gross_kobo=order.total_kobo))
    from .ledger import earning_recognized
    earning_recognized(earning)
    from .community import award_activity
    award_activity(order)

@transaction.atomic
def generate_settlements(actor,campus,period_end):
    campus=Campus.objects.select_for_update().get(pk=campus.pk)
    if not has_campus_role(actor,campus.pk,"operations"):
        raise PermissionDenied()
    if period_end.weekday()!=6 or period_end>=timezone.localdate():
        raise ValidationError("Select a completed Sunday.")
    # Carry unallocated older earnings forward; never duplicate an allocated earning.
    rows=list(Earning.objects.filter(order__campus=campus,created_at__date__lte=period_end).exclude(order__refunds__state="requested").select_related("order__merchant","runner").order_by("pk").distinct())
    allocated=set(SettlementItem.objects.filter(earning__order__campus=campus).values_list("earning_id","kind"))
    groups={}
    for row in rows:
        for kind,beneficiary,amount in (("merchant",row.order.merchant.owner_id,row.merchant_kobo),("runner",row.runner.user_id,row.runner_kobo)):
            from django.db.models import Sum
            amount-=row.order.refunds.filter(state="simulated").aggregate(n=Sum(kind+"_kobo",default=0))["n"]
            if amount and (row.pk,kind) not in allocated:
                groups.setdefault((kind,beneficiary),[]).append((row,amount))
    for (kind,beneficiary),items in groups.items():
        settlement,created=Settlement.objects.get_or_create(campus=campus,kind=kind,beneficiary_id=beneficiary,period_end=period_end,defaults=dict(amount_kobo=0,created_by=actor))
        if settlement.state!="draft":
            continue
        SettlementItem.objects.bulk_create([SettlementItem(settlement=settlement,earning=row,kind=kind,amount_kobo=amount) for row,amount in items])
        settlement.amount_kobo+=sum(amount for row,amount in items)
        settlement.save(update_fields=["amount_kobo"])
    return Settlement.objects.filter(campus=campus,period_end=period_end).order_by("pk")

@transaction.atomic
def settlement_action(actor,pk,action):
    # Same campus lock ordering as batch generation.
    existing=get_object_or_404(Settlement,pk=pk)
    Campus.objects.select_for_update().get(pk=existing.campus_id)
    s=Settlement.objects.select_for_update().get(pk=pk)
    if not has_campus_role(actor,s.campus_id,"operations") or actor.pk==s.beneficiary_id:
        raise PermissionDenied()
    if action=="approve":
        if s.created_by_id==actor.pk:
            raise PermissionDenied("Separate approver required.")
        if s.state!="draft":
            raise Conflict("Settlement not awaiting approval.")
        s.approved_by=actor
        s.state="approved"
    elif action=="simulate":
        if s.state!="approved":
            raise Conflict("Settlement not approved.")
        from .ledger import settlement_simulated
        settlement_simulated(s)
        s.state="simulated"
    else:
        raise ValidationError("Unknown action.")
    s.save(update_fields=["approved_by","state"])
    return s
