"""Compare source records against every expected posting, not just journal balance."""
from collections import defaultdict
from django.db import transaction
from django.db import connection
from functools import wraps
from .models import JournalTransfer, Earning, Refund, Settlement
from orders.models import Order
from .ledger import CLEARING, REVENUE, liability, payable, post


def consistent_snapshot(fn):
    @wraps(fn)
    def wrapped(*args,**kwargs):
        if connection.in_atomic_block:
            return fn(*args,**kwargs)
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            return fn(*args,**kwargs)
    return wrapped


def expected_postings(campus):
    expected = {}
    def add(ref, debit, credit, amount, order=None):
        if amount:
            expected[ref] = dict(campus_id=campus.pk, order_id=order, debit=debit, credit=credit, amount_kobo=amount)
    for o in Order.objects.filter(campus=campus, state="paid", payment__state="verified").select_related("payment", "merchant"):
        if o.payment.amount_kobo != o.total_kobo or o.payment.currency != "NGN":
            continue
        add(f"payment:{o.pk}", CLEARING, liability(o), o.total_kobo, o.pk)
        e = Earning.objects.filter(order=o).select_related("runner").first()
        if e:
            for kind, account in (("merchant",payable("merchant",o.merchant.owner_id)),("runner",payable("runner",e.runner.user_id)),("platform",REVENUE)):
                add(f"earning:{o.pk}:{kind}",liability(o),account,getattr(e,kind+"_kobo"),o.pk)
        for r in Refund.objects.filter(order=o,state="simulated"):
            if e:
                for kind, beneficiary in (("merchant",o.merchant.owner_id),("runner",e.runner.user_id),("platform",None)):
                    recovery=kind!="platform" and getattr(r,kind+"_recovery")
                    account=(f"receivable:{kind}:{beneficiary}" if recovery else payable(kind,beneficiary)) if beneficiary else REVENUE
                    add(f"refund:{r.pk}:reverse:{kind}",account,liability(o),getattr(r,kind+"_kobo"),o.pk)
            add(f"refund:{r.pk}",liability(o),CLEARING,r.amount_kobo,o.pk)
    for s in Settlement.objects.filter(campus=campus,state="simulated"):
        add(f"settlement:{s.pk}",payable(s.kind,s.beneficiary_id),CLEARING,s.amount_kobo)
    return expected


@consistent_snapshot
def reconcile(campus):
    expected=expected_postings(campus)
    actual={r.reference:r for r in JournalTransfer.objects.filter(campus=campus)}
    discrepancies=[]
    for ref, values in expected.items():
        row=actual.get(ref)
        if row is None:
            discrepancies.append({"reference":ref,"kind":"missing"})
        elif any(getattr(row,k)!=v for k,v in values.items()):
            discrepancies.append({"reference":ref,"kind":"mismatch"})
    discrepancies.extend({"reference":ref,"kind":"unexpected"} for ref in actual.keys()-expected.keys())
    for o in Order.objects.filter(campus=campus,payment__state="verified").select_related("payment"):
        if o.state!="paid" or o.payment.amount_kobo!=o.total_kobo or o.payment.currency!="NGN":
            discrepancies.append({"reference":str(o.pk),"kind":"invalid_verified_payment"})
        from django.db.models import Sum
        total=o.refunds.filter(state="simulated").aggregate(n=Sum("amount_kobo",default=0))["n"]
        if total>o.total_kobo:
            discrepancies.append({"reference":str(o.pk),"kind":"refund_exceeds_payment"})
    for e in Earning.objects.filter(order__campus=campus).select_related("order__payment","order__delivery"):
        if e.gross_kobo!=e.order.total_kobo or e.order.payment.state!="verified" or e.order.delivery.state!="delivered":
            discrepancies.append({"reference":f"earning:{e.order_id}","kind":"invalid_earning_source"})
    for s in Settlement.objects.filter(campus=campus):
        from django.db.models import Sum
        if s.items.aggregate(n=Sum("amount_kobo",default=0))["n"]!=s.amount_kobo:
            discrepancies.append({"reference":f"settlement:{s.pk}","kind":"settlement_item_mismatch"})
        if s.state in ("approved","simulated") and (not s.approved_by_id or s.approved_by_id in (s.created_by_id,s.beneficiary_id)):
            discrepancies.append({"reference":f"settlement:{s.pk}","kind":"invalid_settlement_approval"})
    balances=defaultdict(int)
    for r in actual.values():
        balances[r.debit]+=r.amount_kobo
        balances[r.credit]-=r.amount_kobo
    return {"environment":"simulation","balanced":sum(balances.values())==0,
            "postings":len(actual),"discrepancy_count":len(discrepancies),
            "discrepancies":discrepancies[:100],"balances":dict(sorted(balances.items()))}


@transaction.atomic
def backfill(campus):
    from campuses.models import Campus
    Campus.objects.select_for_update().get(pk=campus.pk)
    # Only missing deterministic source-backed postings. Never overwrite a mismatch.
    expected=expected_postings(campus)
    existing=set(JournalTransfer.objects.filter(campus=campus).values_list("reference",flat=True))
    for ref, values in expected.items():
        if ref not in existing:
            post(ref,campus.pk,values["debit"],values["credit"],values["amount_kobo"],values["order_id"])
    return reconcile(campus)
