"""Order-specific capabilities; no guest identity or live payment is asserted."""
import hashlib,os,re,secrets
from datetime import timedelta
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import NotFound
from accounts.permissions import has_campus_role
from .models import Order,GuestPaymentLink,GuestPaymentAttribution,GuestPaymentRevocation
from .services import Conflict,record_verified_event


def digest(token):
    if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):raise NotFound('Payment link unavailable.')
    return hashlib.sha256(token.encode()).hexdigest()

def available(link):
    return not hasattr(link,'revocation') and link.state=='active' and link.expires_at>timezone.now() and link.order.state=='pending' and link.order.expires_at>timezone.now() and link.order.total_kobo==link.amount_kobo and link.order.payment.amount_kobo==link.amount_kobo and link.order.payment.currency=='NGN' and link.order.payment.state=='pending' and has_campus_role(link.order.customer,link.order.campus_id,'customer')

def owner_data(link):
    return {'id':str(link.pk),'state':'revoked' if hasattr(link,'revocation') else link.state if link.state!='active' or available(link) else 'closed','expires_at':link.expires_at,'environment':'simulation'}

@transaction.atomic
def create_link(actor,order_id):
    order=get_object_or_404(Order.objects.select_for_update(of=('self',)).select_related('payment'),pk=order_id,customer=actor)
    if not has_campus_role(actor,order.campus_id,'customer') or not actor.is_active:raise NotFound()
    if order.state!='pending' or order.expires_at<=timezone.now() or order.payment.state!='pending':raise Conflict('Only a current unpaid order can be shared.')
    if order.payment.amount_kobo!=order.total_kobo or order.payment.currency!='NGN':raise Conflict('Payment snapshot changed.')
    if order.total_kobo>5000000000000:raise Conflict('Order exceeds the supported simulated payment amount.')
    from finance.models import Sponsorship
    if Sponsorship.objects.filter(order=order,state__in=['invited','accepted']).exists():raise Conflict('Withdraw the named sponsor invitation before creating a guest link.')
    active=GuestPaymentLink.objects.filter(order=order,state='active')
    GuestPaymentRevocation.objects.bulk_create([GuestPaymentRevocation(link=row) for row in active],ignore_conflicts=True)
    active.update(state='revoked')
    token=secrets.token_urlsafe(32)
    link=GuestPaymentLink.objects.create(order=order,token_digest=digest(token),amount_kobo=order.total_kobo,expires_at=min(order.expires_at,timezone.now()+timedelta(minutes=15)))
    return link,token

@transaction.atomic
def revoke_link(actor,pk):
    row=get_object_or_404(GuestPaymentLink.objects.filter(order__customer=actor),pk=pk)
    Order.objects.select_for_update().get(pk=row.order_id)
    row=GuestPaymentLink.objects.select_for_update().select_related('order').get(pk=pk)
    GuestPaymentRevocation.objects.get_or_create(link=row)
    if row.state=='active':row.state='revoked';row.save(update_fields=['state'])
    return row

def resolve_link(token):
    row=GuestPaymentLink.objects.select_related('order').filter(token_digest=digest(token)).first()
    if row is None or not available(row):raise NotFound('Payment link unavailable.')
    # No student, order ID, campus, items, delivery point or payment reference.
    return {'amount_kobo':row.amount_kobo,'currency':'NGN','expires_at':row.expires_at,'environment':'simulation','simulation_enabled':os.getenv('NESTLY_GUEST_TEST_PAYMENTS_ENABLED')=='1'}

@transaction.atomic
def simulate_payment(token,key):
    if os.getenv('NESTLY_GUEST_TEST_PAYMENTS_ENABLED')!='1':raise NotFound('Simulated guest payments are disabled.')
    row=GuestPaymentLink.objects.filter(token_digest=digest(token)).first()
    if row is None:raise NotFound('Payment link unavailable.')
    order=Order.objects.select_for_update().get(pk=row.order_id)
    row=GuestPaymentLink.objects.select_for_update().select_related('order').get(pk=row.pk)
    if row.expires_at<=timezone.now() or hasattr(row,'revocation'):raise NotFound('Payment link unavailable.')
    if row.state=='paid':
        if row.consumed_key!=key:raise Conflict('This link has already been used.')
        # Same-key replay confirms only this capability's original receipt.
        return {'state':'paid','amount_kobo':row.amount_kobo,'currency':'NGN','receipt':str(row.receipt),'environment':'simulation'}
    if not available(row):raise NotFound('Payment link unavailable.')
    from finance.models import Sponsorship
    if Sponsorship.objects.filter(order=order,state__in=['invited','accepted']).exists():raise Conflict('Payment authority changed; request a new link.')
    payment=order.payment
    if payment.currency!='NGN' or payment.state!='pending' or payment.amount_kobo!=row.amount_kobo or order.total_kobo!=row.amount_kobo:raise Conflict('Payment snapshot changed.')
    event=record_verified_event(payment.reference,'guest-link:'+str(row.pk),row.amount_kobo,'NGN',guest_link=row,guest_key=key)
    if event.outcome!='verified':raise Conflict('Payment could not be verified.')
    return {'state':'paid','amount_kobo':row.amount_kobo,'currency':'NGN','receipt':str(row.receipt),'environment':'simulation'}
