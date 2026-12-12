import uuid
from datetime import datetime, timezone
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from campuses.models import Campus
from accounts.models import RoleAssignment
from marketplace.models import Merchant,MerchantHours,MerchantApplication
from marketplace.trading import is_accepting,trading_condition

@pytest.fixture
def shops(db):
    users=[get_user_model().objects.create_user(username=n) for n in ['applicant','operator','outsider']]
    campus=Campus.objects.create(slug='merchant-test',name='Merchant test',active=True)
    RoleAssignment.objects.create(user=users[1],campus=campus,role='operations')
    return users,campus

def test_application_requires_independent_scoped_review_and_replays(shops):
    users,campus=shops;c=APIClient();url='/api/v1/merchant/applications/'
    assert c.get(url).status_code==403
    c.force_authenticate(users[0]);payload={'campus':campus.slug,'name':'Care shop','kind':'care','key':str(uuid.uuid4())}
    first=c.post(url,payload,format='json');assert first.status_code==201
    assert not Merchant.objects.exists() and not RoleAssignment.objects.filter(user=users[0]).exists()
    assert c.post(url,payload,format='json').status_code==200
    assert c.post(url,{**payload,'name':'Changed'},format='json').status_code==409
    review=f"{url}{first.json()['id']}/review/"
    assert c.post(review,{'action':'approve'},format='json').status_code==404
    RoleAssignment.objects.create(user=users[0],campus=campus,role='operations')
    assert c.post(review,{'action':'approve'},format='json').status_code==403
    c.force_authenticate(users[2]);assert c.get(f'/api/v1/campuses/{campus.slug}/merchant-applications/').status_code==403
    c.force_authenticate(users[1]);assert c.post(review,{'action':'approve'},format='json').status_code==200
    assert c.post(review,{'action':'approve'},format='json').status_code==200
    assert Merchant.objects.count()==1 and RoleAssignment.objects.filter(user=users[0],role='merchant').count()==1
    assert c.post(review,{'action':'reject','note':'late'},format='json').status_code==409

def test_shop_settings_scope_versions_and_unknown_fields(shops):
    users,campus=shops;shop=Merchant.objects.create(owner=users[0],campus=campus,name='Shop',approved=True,active=True)
    RoleAssignment.objects.create(user=users[0],campus=campus,role='merchant');c=APIClient();c.force_authenticate(users[0]);url=f'/api/v1/merchant/{shop.pk}/profile/'
    assert c.patch(url,{'version':1,'owner':users[2].pk},format='json').status_code==400
    response=c.patch(url,{'version':1,'accepting_orders':False,'hours':[{'day':0,'opens_at':'22:00','closes_at':'02:00'}]},format='json')
    assert response.status_code==200 and response.json()['version']==2 and not response.json()['open_now']
    assert c.get(f'/api/v1/merchant/{shop.pk}/dashboard/').json()['net_recognized_earnings_kobo']==0
    assert c.get(f'/api/v1/merchant/{shop.pk}/orders/').json()['count']==0
    assert response['Cache-Control']=='private, no-store'
    assert c.patch(url,{'version':1,'name':'Stale'},format='json').status_code==409
    assert c.patch(url,{'version':2,'hours':[{'day':0,'opens_at':'09:00','closes_at':'09:00'}]},format='json').status_code==400
    c.force_authenticate(users[2]);assert c.get(url).status_code==404
    assert c.get(f'/api/v1/merchant/{shop.pk}/dashboard/').status_code==404
    assert c.get(f'/api/v1/merchant/{shop.pk}/orders/').status_code==404

@pytest.mark.parametrize('instant,expected',[('2026-12-14T20:59:59+00:00',False),('2026-12-14T21:00:00+00:00',True),('2026-12-15T00:59:59+00:00',True),('2026-12-15T01:00:00+00:00',False)])
def test_overnight_hours_match_public_query_at_boundaries(shops,instant,expected):
    users,campus=shops;shop=Merchant.objects.create(owner=users[0],campus=campus,name='Night kitchen',schedule_enabled=True)
    MerchantHours.objects.create(merchant=shop,day=0,opens_at='22:00',closes_at='02:00');moment=datetime.fromisoformat(instant)
    assert is_accepting(shop,moment)==expected
    assert Merchant.objects.filter(pk=shop.pk).filter(trading_condition(moment=moment)).exists()==expected


def test_closed_shop_does_not_reserve_inventory(shops):
    from marketplace.models import Product
    from orders.services import checkout,Conflict
    users,campus=shops;RoleAssignment.objects.create(user=users[2],campus=campus,role='customer')
    shop=Merchant.objects.create(owner=users[0],campus=campus,name='Closed',approved=True,active=True,accepting_orders=False)
    product=Product.objects.create(merchant=shop,name='Rice',category='eats',price_kobo=10000,stock=5,active=True)
    with pytest.raises(Conflict):checkout(users[2],campus,[{'product':product.pk,'quantity':1}],uuid.uuid4())
    product.refresh_from_db();assert product.stock==5
    c=APIClient();assert c.get(f'/api/v1/campuses/{campus.slug}/products/').json()['count']==0


def test_queue_reuses_delivery_versions_and_hides_other_shops(shops):
    from marketplace.models import Product
    from campuses.models import CollectionPoint
    from orders.services import checkout,record_verified_event
    from delivery.services import request_delivery
    users,campus=shops;campus.internal_runner_allowed=True;campus.save()
    RoleAssignment.objects.create(user=users[0],campus=campus,role='merchant');RoleAssignment.objects.create(user=users[2],campus=campus,role='customer')
    shop=Merchant.objects.create(owner=users[0],campus=campus,name='Kitchen',approved=True,active=True)
    product=Product.objects.create(merchant=shop,name='Rice',category='eats',price_kobo=10000,stock=5,active=True)
    order,_=checkout(users[2],campus,[{'product':product.pk,'quantity':1}],uuid.uuid4())
    record_verified_event(order.payment.reference,'merchant-queue-test',10000,'NGN')
    point=CollectionPoint.objects.create(campus=campus,name='Gate',active=True);delivery,_=request_delivery(users[2],order.pk,point.pk)
    c=APIClient();c.force_authenticate(users[0]);base=f'/api/v1/merchant/{shop.pk}/orders/'
    data=c.get(base).json();assert data['count']==1 and data['results'][0]['lines'][0]['name']=='Rice'
    assert 'customer' not in data['results'][0] and 'payment' not in data['results'][0]
    target=base+str(order.pk)+'/'
    assert c.post(target,{'action':'prepare','version':1},format='json').status_code==200
    assert c.post(target,{'action':'ready','version':1},format='json').status_code==409
    assert c.post(target,{'action':'ready','version':2},format='json').status_code==200
    assert c.post(target,{'action':'assign','version':3},format='json').status_code==400
    dashboard=c.get(f'/api/v1/merchant/{shop.pk}/dashboard/').json();assert dashboard['gross_product_sales_kobo']==10000 and dashboard['net_recognized_earnings_kobo']==0
    c.force_authenticate(users[1]);assert c.get(base).status_code==404


def test_reviewed_application_cannot_be_rewritten_or_deleted(shops):
    from django.db import transaction,DatabaseError
    from marketplace.merchant_services import apply,review
    users,campus=shops;row,_=apply(users[0],{'campus':campus.slug,'name':'Kitchen','kind':'eats','key':uuid.uuid4()})
    review(users[1],row.pk,'approve')
    with pytest.raises(DatabaseError),transaction.atomic():MerchantApplication.objects.filter(pk=row.pk).update(note='rewritten')
    with pytest.raises(DatabaseError),transaction.atomic():MerchantApplication.objects.filter(pk=row.pk).delete()


@pytest.mark.django_db(transaction=True)
def test_concurrent_application_and_review_create_one_shop():
    from concurrent.futures import ThreadPoolExecutor
    from django.db import close_old_connections
    from marketplace.merchant_services import apply,review
    applicant=get_user_model().objects.create_user(username='concurrent-applicant');operator=get_user_model().objects.create_user(username='concurrent-operator')
    campus=Campus.objects.create(slug='concurrent-shop',name='Concurrent',active=True)
    RoleAssignment.objects.create(user=operator,campus=campus,role='operations');key=uuid.uuid4()
    def submit(_):
        close_old_connections()
        try:return apply(applicant,{'campus':campus.slug,'name':'Kitchen','kind':'eats','key':key})[0].pk
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:ids=list(pool.map(submit,range(2)))
    assert ids[0]==ids[1] and MerchantApplication.objects.count()==1
    def approve(_):
        close_old_connections()
        try:return review(operator,ids[0],'approve').merchant_id
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:shops=list(pool.map(approve,range(2)))
    assert shops[0]==shops[1] and Merchant.objects.count()==1


@pytest.mark.django_db(transaction=True)
def test_cold_public_catalogue_burst_has_bounded_database_reads():
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from django.db import connection,close_old_connections
    from django.test import RequestFactory
    from django.core.cache import caches
    from marketplace.models import Product
    from marketplace.views import PublicProducts
    user=get_user_model().objects.create_user(username='burst-shop')
    campus=Campus.objects.create(slug='burst-shop',name='Burst',active=True)
    shop=Merchant.objects.create(owner=user,campus=campus,name='Shop',approved=True,active=True)
    Product.objects.create(merchant=shop,name='Rice',category='eats',price_kobo=10000,stock=5,active=True)
    caches['public_catalogue'].clear();barrier=threading.Barrier(16);guard=threading.Lock();queries=[]
    def observe(execute,sql,params,many,context):
        if sql.lstrip().upper().startswith('SELECT'):
            with guard:queries.append(1)
        return execute(sql,params,many,context)
    def fetch(_):
        close_old_connections();barrier.wait()
        try:
            with connection.execute_wrapper(observe):return PublicProducts.as_view()(RequestFactory().get('/'),slug=campus.slug).status_code
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=16) as pool:assert list(pool.map(fetch,range(16)))==[200]*16
    assert len(queries)==2  # One count and one projection, irrespective of the burst.
