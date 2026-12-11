import uuid
from datetime import timedelta
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import pytest
from django.contrib.auth import get_user_model
from django.db import transaction,DatabaseError,close_old_connections
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.exceptions import PermissionDenied
from django.http import Http404
from test_delivery import setup_delivery
from accounts.models import RoleAssignment
from marketplace.models import Product
from orders.models import Order
from orders.services import Conflict,cancel,record_verified_event
from delivery.models import Runner,Delivery,DeliveryEvent
from delivery.services import transition
from finance.models import Tariff,Earning
from finance.reconciliation import reconcile
from extended.models import Bundle,BundleReservation,Gift,ParcelPolicy,SourcingRequest,Quote,ServiceEvent
from extended import services as s


def bundle(fixture,quantity=1):
    users,campus,point,base=fixture
    product=Product.objects.get(merchant=base.merchant)
    return s.save_bundle(users['merchant'],base.merchant_id,'Care starter','care','Catalogue care items',True,[dict(product=product.pk,quantity=quantity)])


def recipient(fixture):
    users,campus,point,base=fixture
    RoleAssignment.objects.get_or_create(user=users['outsider'],campus=campus,role='customer')
    return users['outsider']


def delivery(fixture):
    _,campus,point,_=fixture
    Tariff.objects.get_or_create(campus=campus,mode='saver',defaults=dict(enabled=True,fee_kobo=2000,runner_kobo=1500))
    return dict(mode='saver',point=point.pk,expected_fee_kobo=2000)


def assigned(fixture):
    u,c,p,o=fixture
    r=s.create_request(u['customer'],c,uuid.uuid4(),'request','Please source a care pack')
    return s.request_action(u['operations'],r.pk,r.version,'assign',merchant=o.merchant_id)


@pytest.mark.django_db
def test_bundle_price_snapshot_stock_and_stable_retry(setup_delivery):
    u,c,p,o=setup_delivery
    b=bundle(setup_delivery,2)
    key=uuid.uuid4()
    d=delivery(setup_delivery)
    order,created=s.reserve_bundle(u['customer'],b.pk,b.version,40000,key,d,quantity=2)
    assert created and order.total_kobo==42000
    product=Product.objects.get(merchant=o.merchant)
    assert product.stock==5
    # Existing reservations remain replayable after a catalogue edit or unpublishing.
    Product.objects.filter(pk=product.pk).update(price_kobo=11000)
    Bundle.objects.filter(pk=b.pk).update(active=False)
    assert s.reserve_bundle(u['customer'],b.pk,b.version,40000,key,d,quantity=2)[0].pk==order.pk
    with pytest.raises(Conflict):s.reserve_bundle(u['customer'],b.pk,b.version,20000,key,d)
    assert BundleReservation.objects.count()==1
    cancel(order.pk,u['customer'])
    product.refresh_from_db();assert product.stock==9


@pytest.mark.django_db
def test_bundle_permissions_and_stale_configuration(setup_delivery):
    u,c,p,o=setup_delivery
    b=bundle(setup_delivery)
    with pytest.raises(Http404):
        s.save_bundle(u['customer'],o.merchant_id,'Other','packs','',True,[dict(product=Product.objects.get(merchant=o.merchant).pk,quantity=1)])
    Bundle.objects.filter(pk=b.pk).update(version=2)
    with pytest.raises(Conflict):s.reserve_bundle(u['customer'],b.pk,1,10000,uuid.uuid4())
    client=APIClient();client.force_authenticate(u['outsider'])
    assert client.get('/api/v1/bundles/manage/').data['results']==[]


@pytest.mark.django_db
def test_quote_private_assignment_price_change_expiry_and_order_replay(setup_delivery):
    u,c,p,o=setup_delivery
    r=assigned(setup_delivery)
    d=delivery(setup_delivery)
    product=Product.objects.get(merchant=o.merchant)
    q=s.offer_quote(u['merchant'],r.pk,r.version,[dict(product=product.pk,quantity=2)],timezone.now()+timedelta(hours=1))
    r.refresh_from_db();key=uuid.uuid4()
    assert product.stock==9  # Quoting does not reserve.
    client=APIClient();client.force_authenticate(u['outsider'])
    assert client.get('/api/v1/service-requests/').data['results']==[]
    assert client.get(f'/api/v1/service-requests/{r.pk}/record.pdf').status_code==404
    with patch('extended.services.timezone.now',return_value=q.valid_until+timedelta(seconds=1)):
        with pytest.raises(Conflict):s.accept_quote(u['customer'],r.pk,q.pk,r.version,key,d)
    Product.objects.filter(pk=product.pk).update(price_kobo=10001)
    with pytest.raises(Conflict):s.accept_quote(u['customer'],r.pk,q.pk,r.version,key,d)
    r.refresh_from_db();assert r.order_id is None
    q=s.offer_quote(u['merchant'],r.pk,r.version,[dict(product=product.pk,quantity=2)],timezone.now()+timedelta(hours=1))
    r.refresh_from_db()
    order,created=s.accept_quote(u['customer'],r.pk,q.pk,r.version,key,d)
    assert created and order.total_kobo==22002
    assert s.accept_quote(u['customer'],r.pk,q.pk,r.version,key,d)[0].pk==order.pk
    with pytest.raises(Conflict):s.accept_quote(u['customer'],r.pk,q.pk,r.version,uuid.uuid4(),d)
    with pytest.raises(DatabaseError),transaction.atomic():Quote.objects.filter(pk=q.pk).update(total_kobo=1)
    client.force_authenticate(u['customer'])
    response=client.get(f'/api/v1/service-requests/{r.pk}/record.pdf')
    assert response.status_code==200 and response.content.startswith(b'%PDF-')


@pytest.mark.django_db
def test_reassignment_supersedes_previous_quote(setup_delivery):
    u,c,p,o=setup_delivery
    r=assigned(setup_delivery)
    q=s.offer_quote(u['merchant'],r.pk,r.version,[dict(product=Product.objects.get(merchant=o.merchant).pk,quantity=1)],timezone.now()+timedelta(hours=1))
    r.refresh_from_db()
    s.request_action(u['operations'],r.pk,r.version,'assign',merchant=o.merchant_id)
    with pytest.raises(Conflict):s.accept_quote(u['customer'],r.pk,q.pk,q.revision,uuid.uuid4())


@pytest.mark.django_db
def test_gift_consent_privacy_reservation_and_recipient_delivery(setup_delivery):
    u,c,p,o=setup_delivery
    target=recipient(setup_delivery);b=bundle(setup_delivery)
    Tariff.objects.create(campus=c,mode='saver',enabled=True,fee_kobo=2000,runner_kobo=1500)
    gift=s.invite_gift(u['customer'],b.pk,b.version,10000,uuid.uuid4(),target.username,'Thinking of you')
    payload=dict(mode='saver',point=p.pk,expected_fee_kobo=2000)
    with pytest.raises(Conflict):s.reserve_gift(u['customer'],gift.pk,uuid.uuid4(),payload)
    with pytest.raises(PermissionDenied):s.gift_action(u['customer'],gift.pk,'accept',p.pk)
    s.gift_action(target,gift.pk,'accept',p.pk)
    key=uuid.uuid4();order,created=s.reserve_gift(u['customer'],gift.pk,key,payload)
    assert created and order.total_kobo==12000
    assert s.reserve_gift(u['customer'],gift.pk,key,payload)[0].pk==order.pk
    with pytest.raises(Conflict):s.reserve_gift(u['customer'],gift.pk,key,{**payload,'expected_fee_kobo':999})
    record_verified_event(order.payment.reference,'care-paid',order.total_kobo,'NGN')
    d=Delivery.objects.get(order=order)
    runner=Runner.objects.create(user=u['runner'],campus=c,verified=True,available=True)
    for role,action in [('merchant','prepare'),('merchant','ready'),('operations','assign'),('runner','accept'),('runner','pickup')]:
        transition(u[role],d.pk,action,d.version,runner.pk);d.refresh_from_db()
    with pytest.raises(PermissionDenied):transition(u['customer'],d.pk,'confirm',d.version)
    transition(target,d.pk,'confirm',d.version)
    assert DeliveryEvent.objects.filter(delivery=d,action='confirm',actor=target).exists()
    assert Earning.objects.get(order=order).gross_kobo==12000
    assert reconcile(c)['discrepancy_count']==0
    client=APIClient();client.force_authenticate(target)
    assert client.get(f'/api/v1/deliveries/{d.pk}/').status_code==200
    assert client.get(f'/api/v1/orders/{order.pk}/').status_code==404
    assert client.get(f'/api/v1/gifts/{gift.pk}/record.pdf').status_code==200


@pytest.mark.django_db
def test_gift_revocation_and_changed_bundle_require_new_consent(setup_delivery):
    u,c,p,o=setup_delivery;target=recipient(setup_delivery);b=bundle(setup_delivery)
    gift=s.invite_gift(u['customer'],b.pk,b.version,10000,uuid.uuid4(),target.username,'')
    s.gift_action(target,gift.pk,'revoke')
    with pytest.raises(Conflict):s.gift_action(target,gift.pk,'accept',p.pk)
    gift=s.invite_gift(u['customer'],b.pk,b.version,10000,uuid.uuid4(),target.username,'')
    s.gift_action(target,gift.pk,'accept',p.pk)
    Bundle.objects.filter(pk=b.pk).update(version=2)
    with pytest.raises(Conflict):s.reserve_gift(u['customer'],gift.pk,uuid.uuid4(),dict(point=p.pk,mode='saver',expected_fee_kobo=2000))


@pytest.mark.django_db
def test_parcel_disabled_policy_consent_review_and_no_dispatch(setup_delivery):
    u,c,p,o=setup_delivery;target=recipient(setup_delivery)
    client=APIClient();client.force_authenticate(u['customer'])
    base=f'/api/v1/campuses/{c.slug}/extended-policy/'
    assert client.get(base).data['enabled'] is False
    assert client.post(base,{},format='json').status_code==403
    assert client.post('/api/v1/service-requests/',dict(campus=c.slug,key=str(uuid.uuid4()),kind='parcel',description='Sealed textbooks',recipient=target.username),format='json').status_code==404
    ParcelPolicy.objects.create(campus=c,enabled=True,allowed_contents='Sealed textbooks only',instructions='Permission review at the gate; no external dispatch')
    row=s.create_request(u['customer'],c,uuid.uuid4(),'parcel','Sealed textbooks',target.username)
    with pytest.raises(Conflict):s.request_action(u['operations'],row.pk,row.version,'eligible',note='Within permitted list')
    row=s.request_action(target,row.pk,row.version,'consent')
    RoleAssignment.objects.create(user=u['customer'],campus=c,role='operations')
    with pytest.raises(PermissionDenied):s.request_action(u['customer'],row.pk,row.version,'eligible',note='Self approval')
    row=s.request_action(u['operations'],row.pk,row.version,'eligible',note='Declared contents permitted; no dispatch authorised')
    assert row.state=='eligible' and row.order_id is None
    assert client.get(base).data['dispatch_enabled'] is False
    assert Delivery.objects.count()==0
    row=s.request_action(target,row.pk,row.version,'withdraw')
    assert row.state=='cancelled'
    with pytest.raises(DatabaseError),transaction.atomic():ServiceEvent.objects.filter(subject=f'request:{row.pk}').update(action='erased')


@pytest.mark.django_db(transaction=True)
def test_concurrent_different_bundle_reservations_do_not_oversell(setup_delivery):
    u,c,p,o=setup_delivery;target=recipient(setup_delivery)
    a=bundle(setup_delivery);b=bundle(setup_delivery)
    d=delivery(setup_delivery)
    Product.objects.filter(merchant=o.merchant).update(stock=1)
    def reserve(pair):
        actor,row=pair;close_old_connections()
        try:
            s.reserve_bundle(actor,row.pk,1,10000,uuid.uuid4(),d);return 'reserved'
        except Conflict:return 'conflict'
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve,[(u['customer'],a),(target,b)]))==['conflict','reserved']
    assert Product.objects.get(merchant=o.merchant).stock==0
    assert BundleReservation.objects.count()==1


@pytest.mark.django_db(transaction=True)
def test_concurrent_quote_acceptance_reserves_once(setup_delivery):
    u,c,p,o=setup_delivery;r=assigned(setup_delivery)
    d=delivery(setup_delivery)
    q=s.offer_quote(u['merchant'],r.pk,r.version,[dict(product=Product.objects.get(merchant=o.merchant).pk,quantity=2)],timezone.now()+timedelta(hours=1))
    r.refresh_from_db();key=uuid.uuid4()
    def accept(_):
        close_old_connections()
        try:return str(s.accept_quote(u['customer'],r.pk,q.pk,r.version,key,d)[0].pk)
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(accept,[1,2]))
    assert result[0]==result[1]
    assert Product.objects.get(merchant=o.merchant).stock==7


@pytest.mark.django_db(transaction=True)
def test_gift_withdrawal_racing_reservation_keeps_consent_consistent(setup_delivery):
    u,c,p,o=setup_delivery;target=recipient(setup_delivery);b=bundle(setup_delivery)
    Tariff.objects.create(campus=c,mode='saver',enabled=True,fee_kobo=2000,runner_kobo=1500)
    gift=s.invite_gift(u['customer'],b.pk,1,10000,uuid.uuid4(),target.username,'')
    s.gift_action(target,gift.pk,'accept',p.pk)
    def work(action):
        close_old_connections()
        try:
            if action=='reserve':s.reserve_gift(u['customer'],gift.pk,uuid.uuid4(),dict(mode='saver',point=p.pk,expected_fee_kobo=2000))
            else:s.gift_action(target,gift.pk,'revoke')
            return 'done'
        except Conflict:return 'conflict'
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:assert sorted(pool.map(work,['reserve','revoke']))==['conflict','done']
    gift.refresh_from_db()
    assert (gift.state=='accepted' and gift.order_id is not None) or (gift.state=='revoked' and gift.order_id is None)


@pytest.mark.django_db
def test_deactivated_bundle_product_does_not_break_public_catalogue(setup_delivery):
    u,c,p,o=setup_delivery;b=bundle(setup_delivery)
    Product.objects.filter(merchant=o.merchant).update(active=False)
    client=APIClient()
    response=client.get(f'/api/v1/campuses/{c.slug}/bundles/')
    assert response.status_code==200
    assert response.data['results'][0]['available'] is False
    assert response.data['results'][0]['items']==[]
