import hashlib,secrets,uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
import pytest
from django.core.cache import cache
from django.db import DatabaseError,close_old_connections,transaction
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.exceptions import NotFound,APIException
from test_delivery import setup_delivery
from orders.guest_payments import create_link,revoke_link,resolve_link,simulate_payment
from orders.models import GuestPaymentLink,GuestPaymentAttribution,GuestPaymentRevocation,PaymentEvent
from orders.services import Conflict,cancel
from finance.models import JournalTransfer,RewardEntry
from finance.community import invite_sponsor,sponsorship_action,award_activity

pytestmark=pytest.mark.django_db

@pytest.fixture(autouse=True)
def simulation(monkeypatch):
    monkeypatch.setenv('NESTLY_GUEST_TEST_PAYMENTS_ENABLED','1');cache.clear()

def guest():
    client=APIClient(enforce_csrf_checks=True);response=client.get('/api/v1/payment-links/session/')
    assert response.status_code==200 and response['Cache-Control']=='private, no-store'
    client.credentials(HTTP_X_CSRFTOKEN=response.json()['csrf']);return client

def test_capability_hash_and_minimum_disclosure(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    assert row.token_digest==hashlib.sha256(token.encode()).hexdigest() and token not in str(row.__dict__)
    assert row.expires_at<=order.expires_at
    response=guest().post('/api/v1/payment-links/resolve/',{'token':token},format='json')
    assert response.status_code==200 and set(response.data)=={'amount_kobo','currency','expires_at','environment','simulation_enabled'}
    assert response['Referrer-Policy']=='no-referrer' and response['Cache-Control']=='private, no-store'
    c=APIClient();c.credentials(HTTP_AUTHORIZATION='Bearer '+token)
    assert c.get(f'/api/v1/orders/{order.pk}/').status_code in (401,403)

def test_owner_management_and_server_owned_amount(setup_delivery):
    users,campus,point,order=setup_delivery;c=APIClient();url=f'/api/v1/orders/{order.pk}/payment-links/'
    for role in ['outsider','merchant','operations','runner']:
        c.force_authenticate(users[role]);assert c.post(url,{},format='json').status_code==404
    c.force_authenticate(users['customer']);assert c.post(url,{'amount_kobo':1},format='json').status_code==400
    response=c.post(url,{},format='json');assert response.status_code==201 and len(response.data['token'])==43
    records=c.get(url).data['results'];assert len(records)==1 and 'token' not in records[0]
    c.force_authenticate(users['outsider']);assert c.post('/api/v1/payment-links/'+response.data['id']+'/revoke/',{},format='json').status_code==404

def test_csrf_origin_consent_and_unexpected_fields(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    url='/api/v1/payment-links/simulate/';data={'token':token,'idempotency_key':str(uuid.uuid4()),'consent':True}
    assert APIClient(enforce_csrf_checks=True).post(url,data,format='json').status_code==403
    c=guest();assert c.post(url,data,format='json',HTTP_ORIGIN='https://evil.example').status_code==403
    for extra in [{'consent':False},{'amount_kobo':1},{'currency':'USD'},{'idempotency_key':'bad'},{'token':token+'x'}]:assert c.post(url,{**data,**extra},format='json').status_code==400
    order.refresh_from_db();assert order.state=='pending' and not PaymentEvent.objects.exists()

def test_payment_conservation_attribution_and_exact_replay(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk);key=uuid.uuid4();stock=order.lines.get().product.stock
    first=simulate_payment(token,key);assert simulate_payment(token,key)==first
    with pytest.raises(Conflict):simulate_payment(token,uuid.uuid4())
    order.refresh_from_db();order.payment.refresh_from_db();assert order.state=='paid' and order.payment.state=='verified' and order.payment.payer_id is None
    attribution=GuestPaymentAttribution.objects.get(payment=order.payment)
    assert attribution.link_id==row.pk and attribution.amount_kobo==order.total_kobo and attribution.environment=='simulation'
    assert JournalTransfer.objects.filter(reference='payment:'+str(order.pk),amount_kobo=order.total_kobo).count()==1
    assert PaymentEvent.objects.filter(payment=order.payment,outcome='verified').count()==1
    assert order.lines.get().product.stock==stock and set(first)=={'state','amount_kobo','currency','receipt','environment'}
    award_activity(order);assert not RewardEntry.objects.exists()

def test_rotation_and_post_payment_revocation(setup_delivery):
    users,campus,point,order=setup_delivery;old,token=create_link(users['customer'],order.pk);row,new_token=create_link(users['customer'],order.pk)
    with pytest.raises(NotFound):resolve_link(token)
    key=uuid.uuid4();simulate_payment(new_token,key);revoke_link(users['customer'],row.pk);revoke_link(users['customer'],row.pk)
    with pytest.raises(NotFound):simulate_payment(new_token,key)
    order.refresh_from_db();assert order.state=='paid' and GuestPaymentAttribution.objects.count()==1
    assert GuestPaymentRevocation.objects.filter(link=row).count()==1

def test_expiry_and_disabled_simulation(setup_delivery,monkeypatch):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    monkeypatch.setenv('NESTLY_GUEST_TEST_PAYMENTS_ENABLED','0');assert resolve_link(token)['simulation_enabled'] is False
    with pytest.raises(NotFound):simulate_payment(token,uuid.uuid4())
    monkeypatch.setenv('NESTLY_GUEST_TEST_PAYMENTS_ENABLED','1');monkeypatch.setattr(timezone,'now',lambda:row.expires_at+timedelta(seconds=1))
    with pytest.raises(NotFound):resolve_link(token)
    with pytest.raises(NotFound):simulate_payment(token,uuid.uuid4())
    assert not PaymentEvent.objects.exists()

def test_named_and_guest_authority_cannot_overlap(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    with pytest.raises(Conflict):invite_sponsor(users['customer'],order.pk,users['outsider'].username)
    revoke_link(users['customer'],row.pk);named=invite_sponsor(users['customer'],order.pk,users['outsider'].username)
    with pytest.raises(Conflict):create_link(users['customer'],order.pk)
    sponsorship_action(users['customer'],named.pk,'revoke');assert create_link(users['customer'],order.pk)[0].state=='active'

def test_immutable_database_guards(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    for values in [{'amount_kobo':1},{'expires_at':row.expires_at+timedelta(days=1)},{'state':'paid'}]:
        with pytest.raises(DatabaseError),transaction.atomic():GuestPaymentLink.objects.filter(pk=row.pk).update(**values)
    simulate_payment(token,uuid.uuid4());revoke_link(users['customer'],row.pk)
    for model,values in [(GuestPaymentAttribution,{'amount_kobo':1}),(GuestPaymentRevocation,{'created_at':timezone.now()}),(GuestPaymentLink,{'state':'active'})]:
        with pytest.raises(DatabaseError),transaction.atomic():model.objects.all().update(**values)
        with pytest.raises(DatabaseError),transaction.atomic():model.objects.all().delete()

@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize('other',['revoke','cancel','same-key','different-key'])
def test_concurrent_settlement_conserves_inventory(setup_delivery,other):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk);key=uuid.uuid4();barrier=Barrier(2)
    def act(second):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            if second and other=='revoke':return revoke_link(users['customer'],row.pk).state
            if second and other=='cancel':return cancel(order.pk,users['customer']).state
            return simulate_payment(token,uuid.uuid4() if second and other=='different-key' else key)['state']
        except APIException as error:return error.status_code
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(act,[False,True]))
    order.refresh_from_db();order.payment.refresh_from_db();assert order.state in ['paid','cancelled','pending'];paid=order.state=='paid'
    assert GuestPaymentAttribution.objects.count()==int(paid) and JournalTransfer.objects.filter(reference='payment:'+str(order.pk)).count()==int(paid)
    assert PaymentEvent.objects.filter(payment=order.payment,outcome='verified').count()==int(paid)
    assert order.lines.get().product.stock==(10 if order.state=='cancelled' else 9)
    if other in ['same-key','different-key']:assert paid
    if other=='same-key':assert results==['paid','paid']
    if other=='revoke':
        with pytest.raises(NotFound):simulate_payment(token,key)

def test_throttle_ignores_spoofed_forwarding_header(setup_delivery):
    c=guest()
    for i in range(60):assert c.post('/api/v1/payment-links/resolve/',{'token':secrets.token_urlsafe(32)},format='json',HTTP_X_FORWARDED_FOR=str(i)).status_code==404
    assert c.post('/api/v1/payment-links/resolve/',{'token':secrets.token_urlsafe(32)},format='json').status_code==429

def test_unverified_attribution_cannot_be_inserted(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    with pytest.raises(DatabaseError),transaction.atomic():GuestPaymentAttribution.objects.create(payment=order.payment,link=row,amount_kobo=order.total_kobo)

def test_changed_order_amount_or_withdrawn_membership_fails_closed(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    from orders.models import Order
    Order.objects.filter(pk=order.pk).update(total_kobo=order.total_kobo+1)
    with pytest.raises(NotFound):simulate_payment(token,uuid.uuid4())
    Order.objects.filter(pk=order.pk).update(total_kobo=order.total_kobo)
    assert resolve_link(token)['amount_kobo']==order.total_kobo
    from accounts.models import RoleAssignment
    RoleAssignment.objects.filter(user=users['customer'],campus=campus).delete()
    with pytest.raises(NotFound):resolve_link(token)
    assert not PaymentEvent.objects.exists()

def test_partial_refunds_preserve_guest_attribution_and_do_not_reopen_capability(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk);key=uuid.uuid4();simulate_payment(token,key)
    from finance.refunds import request_refund,review_refund
    from finance.ledger import liability
    for amount in [2500,7500]:
        refund=request_refund(users['customer'],order.pk,uuid.uuid4(),'Reviewed guest-funded adjustment',amount)
        review_refund(users['operations'],refund.pk,'simulate','Independent simulated partial reversal','retain')
    transfers=list(JournalTransfer.objects.filter(order=order));account=liability(order)
    assert sum(t.amount_kobo for t in transfers if t.credit==account)-sum(t.amount_kobo for t in transfers if t.debit==account)==0
    assert GuestPaymentAttribution.objects.get(payment=order.payment).amount_kobo==order.total_kobo
    assert order.lines.get().product.stock==9
    simulate_payment(token,key);assert PaymentEvent.objects.filter(payment=order.payment).count()==1
    with pytest.raises(Conflict):simulate_payment(token,uuid.uuid4())

def test_private_receipt_labels_guest_instead_of_falsely_attributing_customer(setup_delivery,monkeypatch):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk);simulate_payment(token,uuid.uuid4())
    from django.http import HttpResponse
    captured={}
    def render(title,reference,metadata,*args,**kwargs):captured.update(dict(metadata));return HttpResponse('rendered')
    monkeypatch.setattr('finance.documents.pdf_document',render)
    c=APIClient();c.force_authenticate(users['customer']);response=c.get(f'/api/v1/orders/{order.pk}/documents/receipt.pdf')
    assert response.status_code==200 and captured['Payment attributed to']=='Guest family payer (identity unverified; simulation)'

def test_non_ngn_pending_payment_never_issues_or_verifies_guest_capability(setup_delivery):
    users,campus,point,order=setup_delivery
    from orders.models import Payment
    Payment.objects.filter(order=order).update(currency='USD')
    with pytest.raises(Conflict):create_link(users['customer'],order.pk)
    with pytest.raises(DatabaseError),transaction.atomic():GuestPaymentLink.objects.create(order=order,token_digest=hashlib.sha256(b'not-a-capability').hexdigest(),amount_kobo=order.total_kobo,expires_at=order.expires_at)
    assert not GuestPaymentLink.objects.exists() and not PaymentEvent.objects.exists()

def test_currency_change_invalidates_existing_link_before_any_payment(setup_delivery):
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk)
    from orders.models import Payment
    Payment.objects.filter(order=order).update(currency='USD')
    with pytest.raises(NotFound):resolve_link(token)
    with pytest.raises(NotFound):simulate_payment(token,uuid.uuid4())
    assert not PaymentEvent.objects.exists() and not GuestPaymentAttribution.objects.exists()

def test_guest_funded_owner_detail_is_labelled_simulated_without_webhook_secret(setup_delivery,monkeypatch):
    monkeypatch.delenv('NESTLY_TEST_PAYMENT_SECRET',raising=False)
    users,campus,point,order=setup_delivery;row,token=create_link(users['customer'],order.pk);simulate_payment(token,uuid.uuid4())
    c=APIClient();c.force_authenticate(users['customer']);response=c.get(f'/api/v1/orders/{order.pk}/')
    assert response.status_code==200 and response.data['payment_mode']=='test' and response.data['payment_state']=='verified'
