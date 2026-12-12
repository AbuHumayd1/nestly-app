import hashlib,json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import transaction,connection
from django.db.models import F, Case, When, Value, IntegerField, Exists, OuterRef
from django.utils import timezone
from rest_framework.exceptions import ValidationError,PermissionDenied,APIException
from accounts.permissions import has_campus_role
from marketplace.models import Product,Merchant
from .models import Order,OrderLine,Payment,PaymentEvent
from django.contrib.postgres.expressions import ArraySubquery
from django.db.models.functions import JSONObject

class Conflict(APIException):
    status_code=409
    default_detail="Conflict"

@transaction.atomic
def checkout(customer,campus,lines,key,delivery=None,*,source=None,expected_prices=None):
    # Serialize retries by customer; lock inventory in deterministic primary-key order.
    from accounts.models import RoleAssignment
    membership=RoleAssignment.objects.filter(user_id=OuterRef("pk"),campus_id=campus.pk,campus__active=True,role="customer")
    customer=get_user_model().objects.select_for_update().filter(pk=customer.pk,is_active=True).filter(Exists(membership)).only("pk","is_active").first()
    if customer is None:
        raise PermissionDenied()
    return _checkout_locked(customer,campus,lines,key,delivery,source=source,expected_prices=expected_prices)


@transaction.atomic
def checkout_for_campus(customer,slug,lines,key,delivery=None):
    # Resolve campus and current membership while acquiring the SAME customer lock.
    # Keep the subsequent idempotency read in a separate SQL command: after waiting
    # for a concurrent retry, READ COMMITTED must see its newly committed order.
    from accounts.models import RoleAssignment
    member=RoleAssignment.objects.select_related('user','campus').select_for_update(of=('user',)).filter(
        user_id=customer.pk,user__is_active=True,campus__slug=slug,campus__active=True,role='customer'
    ).only('user_id','campus_id','user__id','user__is_active','campus').first()
    if member is None:
        raise PermissionDenied()
    return _checkout_locked(member.user,member.campus,lines,key,delivery)


def _checkout_locked(customer,campus,lines,key,delivery=None,*,source=None,expected_prices=None):
    # Internal entry point: caller already holds the permission-checked customer lock.
    quantities={line["product"]:line["quantity"] for line in lines}
    if len(quantities)!=len(lines):
        raise ValidationError("Duplicate product.")
    identity=[campus.pk,sorted(quantities.items())]
    if source:
        identity.append([source,sorted((expected_prices or {}).items())])
    if delivery:
        identity.append([delivery['mode'],delivery['point'],str(delivery.get('scheduled_for') or ''),delivery['expected_fee_kobo']])
    fingerprint=hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    response_lines=OrderLine.objects.filter(order_id=OuterRef('pk')).order_by('pk').values(
        line=JSONObject(product_id='product_id',name='name',quantity='quantity',unit_kobo='unit_kobo'))
    old=Order.objects.select_related('payment').annotate(response_lines=ArraySubquery(response_lines)).filter(customer=customer,idempotency_key=key).order_by().first()
    if old:
        if old.fingerprint!=fingerprint:
            raise Conflict("Checkout key was already used for a different cart.")
        return old,False
    products=list(Product.objects.select_for_update(of=("self",)).filter(pk__in=quantities).order_by("pk"))
    if len(products)!=len(quantities) or len({p.merchant_id for p in products})!=1:
        raise ValidationError("Checkout requires available products from one merchant.")
    # Merchant policy is read from the joined row while inventory remains locked.
    merchant=Merchant.objects.select_for_update().only("pk","campus_id","approved","active","accepting_orders","schedule_enabled").get(pk=products[0].merchant_id)
    if merchant.campus_id!=campus.pk or not merchant.approved or not merchant.active:
        raise ValidationError("Merchant unavailable.")
    from marketplace.trading import is_accepting
    if not is_accepting(merchant):raise Conflict('This shop is not accepting new orders right now.')
    if any(not p.active or p.stock<quantities[p.pk] for p in products):
        raise Conflict("Product unavailable or insufficient stock.")
    total=sum(p.price_kobo*quantities[p.pk] for p in products)
    if expected_prices is not None and any(expected_prices.get(p.pk)!=p.price_kobo for p in products):
        raise Conflict("Quoted item prices changed; obtain a refreshed quote or bundle.")
    quote=None
    if delivery:
        from finance.services import price
        quote=price(campus,delivery['mode'],delivery['point'],total,delivery.get('scheduled_for'))
        if quote['fee_kobo']!=delivery['expected_fee_kobo']:
            raise Conflict('Delivery fee changed; refresh pricing.')
        total+=quote['fee_kobo']
    order=Order.objects.create(customer=customer,campus=campus,merchant=merchant,idempotency_key=key,fingerprint=fingerprint,total_kobo=total,expires_at=timezone.now()+timedelta(minutes=15))
    rows=[OrderLine(order=order,product=p,name=p.name,quantity=quantities[p.pk],unit_kobo=p.price_kobo) for p in products]
    OrderLine.objects.bulk_create(rows)
    order.response_lines=[{"product_id":p.product_id,"name":p.name,"quantity":p.quantity,"unit_kobo":p.unit_kobo} for p in rows]
    decrement=next(iter(quantities.values())) if len(quantities)==1 else Case(*[When(pk=pk,then=Value(qty)) for pk,qty in quantities.items()],output_field=IntegerField())
    Product.objects.filter(pk__in=quantities).update(stock=F("stock")-decrement,version=F("version")+1)
    if any(p.stock==quantities[p.pk] for p in products):
        from marketplace.cache import invalidate_public_catalogue
        invalidate_public_catalogue()
    Payment.objects.create(order=order,amount_kobo=total,payer=customer)
    if quote:
        from finance.models import DeliveryQuote
        DeliveryQuote.objects.create(order=order,**quote)
    return order,True

def release_locked(order,state):
    if order.state!=Order.State.PENDING:
        return False
    lines=list(order.lines.order_by("product_id"))
    if not lines:
        raise Conflict('Reservation snapshot is missing; operations review required.')
    order.response_lines=[{"product_id":l.product_id,"name":l.name,"quantity":l.quantity,"unit_kobo":l.unit_kobo} for l in lines]
    # One ordered, materialized row-lock/update statement. RETURNING the locked
    # pre-update stock preserves catalogue invalidation without a separate read.
    table=connection.ops.quote_name(Product._meta.db_table)
    cases=' '.join('WHEN %s THEN %s' for _ in lines)
    params=[[l.product_id for l in lines]]+[v for l in lines for v in (l.product_id,l.quantity)]
    with connection.cursor() as cursor:
        cursor.execute(f'''WITH locked AS MATERIALIZED (
            SELECT id,stock FROM {table} WHERE id=ANY(%s) ORDER BY id FOR UPDATE
        ) UPDATE {table} AS p SET stock=p.stock+CASE p.id {cases} END,
          version=p.version+1 FROM locked WHERE p.id=locked.id RETURNING locked.stock''',params)
        prior_stocks=[row[0] for row in cursor.fetchall()]
    if any(stock==0 for stock in prior_stocks):
        from marketplace.cache import invalidate_public_catalogue
        invalidate_public_catalogue()
    order.state=state
    order.save(update_fields=["state"])
    return True

@transaction.atomic
def cancel(order_id,customer):
    from django.http import Http404
    try:
        order=Order.objects.select_for_update(of=("self",)).select_related("payment").get(pk=order_id,customer=customer)
    except Order.DoesNotExist:
        raise Http404
    if order.state==Order.State.CANCELLED:
        return order
    if not release_locked(order,Order.State.CANCELLED):
        raise Conflict("Only unpaid orders can be cancelled.")
    return order

@transaction.atomic
def expire_one(order_id):
    order=Order.objects.select_for_update().get(pk=order_id)
    if order.expires_at<=timezone.now():
        return release_locked(order,Order.State.EXPIRED)
    return False

@transaction.atomic
def record_verified_event(reference,event_id,amount,currency,*,guest_link=None,guest_key=None):
    # Called only by a trusted, authenticated test adapter; real gateway verification is not enabled.
    payment=Payment.objects.get(reference=reference)
    order=Order.objects.select_for_update().get(pk=payment.order_id)
    payment=Payment.objects.select_for_update().get(pk=payment.pk)
    event,created=PaymentEvent.objects.get_or_create(event_id=event_id,defaults={"payment":payment,"amount_kobo":amount,"currency":currency,"outcome":"received"})
    if not created:
        if event.payment_id!=payment.pk or event.amount_kobo!=amount or event.currency!=currency:
            raise Conflict("Event identifier collision.")
        return event
    now=timezone.now()
    if order.state==Order.State.PENDING and order.expires_at<=now:
        release_locked(order,Order.State.EXPIRED)
    if amount!=payment.amount_kobo or currency!="NGN":
        event.outcome="amount_or_currency_mismatch"
    elif order.state==Order.State.PAID:
        event.outcome="duplicate_payment_review"
    elif order.state!=Order.State.PENDING:
        event.outcome="late_payment_review"
    else:
        event.outcome="verified"
        order.state=Order.State.PAID
        order.paid_at=now
        order.save(update_fields=["state","paid_at"])
        payment.state=Payment.State.VERIFIED
        from finance.models import Sponsorship
        sponsorship=Sponsorship.objects.filter(order=order,state="accepted").first()
        if guest_link is not None:
            from .models import GuestPaymentLink,GuestPaymentAttribution
            if payment.currency!='NGN' or order.total_kobo!=amount or guest_key is None or guest_link.order_id!=order.pk or guest_link.state!='active' or guest_link.expires_at<=now or guest_link.amount_kobo!=amount or sponsorship:
                raise Conflict('Invalid guest payment authority.')
            payment.payer_id=None
        else:
            payment.payer_id=sponsorship.sponsor_id if sponsorship else order.customer_id
        payment.verified_at=now
        payment.save(update_fields=["state","verified_at","payer"])
        if guest_link is not None:
            guest_link.state='paid';guest_link.consumed_key=guest_key;guest_link.paid_at=now
            guest_link.save(update_fields=['state','consumed_key','paid_at'])
            GuestPaymentAttribution.objects.create(payment=payment,link=guest_link,amount_kobo=amount)
    if event.outcome!="verified" and payment.state!=Payment.State.VERIFIED:
        payment.state=Payment.State.REVIEW
        payment.save(update_fields=["state"])
    event.save(update_fields=["outcome"])
    if event.outcome=="verified":
        from finance.ledger import payment_received
        payment_received(order)
        from finance.models import DeliveryQuote
        quote=DeliveryQuote.objects.filter(order=order).first()
        if quote:
            from delivery.models import Delivery,DeliveryEvent
            delivery,created=Delivery.objects.get_or_create(order=order,defaults={"point_id":quote.point_id})
            if created:
                DeliveryEvent.objects.create(delivery=delivery,actor=order.customer,action="paid_request",state=delivery.state)
    return event
