from .models import JournalTransfer
from orders.services import Conflict

CLEARING="test:clearing"
REVENUE="platform:revenue"

def liability(order):
    return f"order:{order.pk}"

def payable(kind,beneficiary):
    return f"payable:{kind}:{beneficiary}"

def post(reference,campus_id,debit,credit,amount,order_id=None):
    if amount==0:
        return
    if amount<0 or debit==credit:
        raise Conflict("Invalid financial posting.")
    values=dict(campus_id=campus_id,order_id=order_id,debit=debit,credit=credit,amount_kobo=amount)
    row,created=JournalTransfer.objects.get_or_create(reference=reference,defaults=values)
    if not created and any(getattr(row,k)!=v for k,v in values.items()):
        raise Conflict("Journal reference collision.")
    return row

def payment_received(order):
    return post(f"payment:{order.pk}",order.campus_id,CLEARING,liability(order),order.total_kobo,order.pk)

def earning_recognized(earning):
    order=earning.order
    payment_received(order)
    for kind,account,amount in (
        ("merchant",payable("merchant",order.merchant.owner_id),earning.merchant_kobo),
        ("runner",payable("runner",earning.runner.user_id),earning.runner_kobo),
        ("platform",REVENUE,earning.platform_kobo)):
        post(f"earning:{order.pk}:{kind}",order.campus_id,liability(order),account,amount,order.pk)

def settlement_simulated(settlement):
    post(f"settlement:{settlement.pk}",settlement.campus_id,payable(settlement.kind,settlement.beneficiary_id),CLEARING,settlement.amount_kobo)

def refund_simulated(refund):
    order=refund.order
    payment_received(order)
    from .models import Earning, SettlementItem
    earning=Earning.objects.filter(order=order).first()
    if earning:
        for kind,beneficiary in (("merchant",order.merchant.owner_id),("runner",earning.runner.user_id),("platform",None)):
            amount=getattr(refund,kind+"_kobo")
            allocated=kind!="platform" and getattr(refund,kind+"_recovery")
            account=(f"receivable:{kind}:{beneficiary}" if allocated else payable(kind,beneficiary)) if beneficiary else REVENUE
            post(f"refund:{refund.pk}:reverse:{kind}",order.campus_id,account,liability(order),amount,order.pk)
    post(f"refund:{refund.pk}",order.campus_id,liability(order),CLEARING,refund.amount_kobo,order.pk)
