import uuid
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from accounts.models import RoleAssignment
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant,Product
from orders.services import checkout,record_verified_event
from delivery.models import Runner,Delivery,DeliveryEvent

@pytest.fixture
def setup_delivery(request):
    # Honor transaction=True for threaded tests; avoid wrapping fixtures in TestCase atomic blocks.
    request.getfixturevalue('transactional_db' if request.node.get_closest_marker('django_db') and request.node.get_closest_marker('django_db').kwargs.get('transaction') else 'db')
    U=get_user_model()
    users={role:U.objects.create_user(username=role) for role in ("customer","merchant","runner","operations","outsider")}
    campus=Campus.objects.create(name="Delivery campus",slug="delivery-campus",active=True,internal_runner_allowed=True)
    for role in ("customer","merchant","runner","operations"):
        RoleAssignment.objects.create(user=users[role],campus=campus,role=role)
    point=CollectionPoint.objects.create(campus=campus,name="Gate",active=True)
    merchant=Merchant.objects.create(owner=users["merchant"],campus=campus,name="Seller",approved=True,active=True)
    product=Product.objects.create(merchant=merchant,name="Rice",category="eats",price_kobo=10000,stock=10,active=True)
    order,_=checkout(users["customer"],campus,[{"product":product.pk,"quantity":1}],uuid.uuid4())
    return users,campus,point,order

def test_delivery_lifecycle(setup_delivery):
    users,campus,point,order=setup_delivery
    c=APIClient()
    def login(role):c.force_authenticate(users[role])
    login("customer")
    data={"order":str(order.pk),"point":point.pk}
    assert c.post("/api/v1/deliveries/",data,format="json").status_code==409
    record_verified_event(order.payment.reference,"delivery-payment",10000,"NGN")
    response=c.post("/api/v1/deliveries/",data,format="json")
    assert response.status_code==201
    pk=response.data["id"]; url=f"/api/v1/deliveries/{pk}/"
    assert c.post("/api/v1/deliveries/",data,format="json").status_code==200
    login("runner")
    runner_url=f"/api/v1/campuses/{campus.slug}/runner/"
    assert c.post(runner_url,{"available":False},format="json").status_code==200
    runner=Runner.objects.get(user=users["runner"])
    assert c.post(runner_url,{"available":True},format="json").status_code==403
    login("operations")
    assert c.post(f"/api/v1/runners/{runner.pk}/verify/",{"verified":True},format="json").status_code==200
    login("runner")
    assert c.post(runner_url,{"available":True},format="json").status_code==200
    def action(role,name,version,**kw):
        login(role)
        return c.post(url,{"action":name,"version":version,**kw},format="json")
    assert action("outsider","prepare",1).status_code==404
    assert action("customer","prepare",1).status_code==403
    assert action("merchant","prepare",1).status_code==200
    assert action("merchant","ready",1).status_code==409
    assert action("merchant","ready",2).status_code==200
    assert action("operations","assign",3,runner=runner.pk).status_code==200
    assert action("runner","accept",4).status_code==200
    assert action("runner","pickup",5).status_code==200
    assert action("runner","confirm",6).status_code==403
    assert action("runner","report",6,note="Gate closed").status_code==200
    assert action("operations","resolve",7,note="Gate reopened").status_code==200
    assert action("customer","confirm",8).status_code==200
    assert Delivery.objects.get(pk=pk).state=="delivered"
    assert DeliveryEvent.objects.filter(delivery_id=pk).count()==9
    assert c.get(url).data["history"][-1]["action"]=="confirm"
    from experience.models import Feedback
    from django.db import transaction,DatabaseError
    feedback={'order':str(order.pk),'rating':5,'body':'Arrived safely'}
    assert c.post('/api/v1/experience/feedback/',feedback,format='json').status_code==201
    assert c.post('/api/v1/experience/feedback/',feedback,format='json').status_code==200
    assert c.post('/api/v1/experience/feedback/',{**feedback,'rating':4},format='json').status_code==409
    with pytest.raises(DatabaseError),transaction.atomic():Feedback.objects.filter(order=order).update(rating=1)
    feedback_url='/api/v1/experience/feedback/'
    assert c.get(feedback_url,{'campus':campus.slug}).json()['summary']=={'count':1,'average_rating':5.0}
    login('operations');report=c.get(feedback_url,{'campus':campus.slug}).json();assert report['count']==1 and 'author' not in report['results'][0]
    assert c.get(feedback_url,{'rating':1}).json()['count']==0
    assert c.get(feedback_url,{'campus':'other-campus'}).json()['count']==0
    assert c.get(feedback_url,{'rating':6}).status_code==400
    assert c.get(feedback_url,{'extra':'field'}).status_code==400
    login('outsider');assert c.get(feedback_url,{'campus':campus.slug}).json()['summary']['count']==0
    login("outsider")
    assert c.get(url).status_code==404

def test_campus_policy_and_collection_point(setup_delivery):
    users,campus,point,order=setup_delivery
    record_verified_event(order.payment.reference,"delivery-payment",10000,"NGN")
    c=APIClient();c.force_authenticate(users["customer"])
    campus.internal_runner_allowed=False;campus.save()
    assert c.post("/api/v1/deliveries/",{"order":str(order.pk),"point":point.pk},format="json").status_code==409
    campus.internal_runner_allowed=True;campus.save()
    point.active=False;point.save()
    assert c.post("/api/v1/deliveries/",{"order":str(order.pk),"point":point.pk},format="json").status_code==404

@pytest.mark.django_db(transaction=True)
def test_concurrent_runner_assignment(setup_delivery):
    from concurrent.futures import ThreadPoolExecutor
    from django.db import close_old_connections
    from delivery.services import request_delivery,transition
    from orders.services import Conflict
    users,campus,point,order=setup_delivery
    product=Product.objects.get(merchant=order.merchant)
    second,_=checkout(users["customer"],campus,[{"product":product.pk,"quantity":1}],uuid.uuid4())
    deliveries=[]
    for i,o in enumerate((order,second)):
        record_verified_event(o.payment.reference,f"assign-{i}",10000,"NGN")
        d,_=request_delivery(users["customer"],o.pk,point.pk)
        transition(users["merchant"],d.pk,"prepare",1)
        transition(users["merchant"],d.pk,"ready",2)
        deliveries.append(d.pk)
    runner=Runner.objects.create(user=users["runner"],campus=campus,verified=True,available=True)
    def assign(pk):
        close_old_connections()
        try:
            transition(users["operations"],pk,"assign",3,runner.pk)
            return "assigned"
        except Conflict:
            return "conflict"
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(assign,deliveries))==["assigned","conflict"]
    assert Delivery.objects.filter(runner=runner,state="assigned").count()==1


def test_delivery_queue_campus_filter_only_narrows_authorised_records(setup_delivery):
    from delivery.services import request_delivery
    users,campus,point,order=setup_delivery
    record_verified_event(order.payment.reference,'queue-campus-payment',10000,'NGN')
    request_delivery(users['customer'],order.pk,point.pk)
    c=APIClient();c.force_authenticate(users['customer'])
    url='/api/v1/deliveries/'
    response=c.get(url+'?campus='+campus.slug)
    assert response.status_code==200 and response.json()['count']==1
    assert response['Cache-Control']=='private, no-store'
    assert c.get(url+'?campus=unassigned').json()['count']==0
    assert c.get(url+'?campus=invalid%20slug').status_code==400
    c.force_authenticate(users['outsider']);assert c.get(url+'?campus='+campus.slug).json()['count']==0


def test_precollection_incident_pauses_without_faking_delivery_and_has_immutable_history(setup_delivery):
    from delivery.services import request_delivery,transition
    from experience.models import SupportCase,AuditEvent
    from django.db import transaction,DatabaseError
    users,campus,point,order=setup_delivery
    record_verified_event(order.payment.reference,'incident-test-paid',10000,'NGN')
    delivery,_=request_delivery(users['customer'],order.pk,point.pk)
    transition(users['merchant'],delivery.pk,'prepare',1);transition(users['merchant'],delivery.pk,'ready',2)
    runner=Runner.objects.create(user=users['runner'],campus=campus,verified=True,available=True)
    transition(users['operations'],delivery.pk,'assign',3,runner.pk)
    client=APIClient();client.force_authenticate(users['runner']);payload={'campus':campus.slug,'kind':'incident','delivery':delivery.pk,'body':'Collection point is inaccessible.','key':str(uuid.uuid4())}
    result=client.post('/api/v1/experience/cases/',payload,format='json');assert result.status_code==201
    assert client.post('/api/v1/experience/cases/',payload,format='json').status_code==200
    assert client.post('/api/v1/experience/cases/',{**payload,'body':'Changed'},format='json').status_code==409
    pk=result.json()['id'];delivery.refresh_from_db();assert delivery.state=='assigned' and delivery.version==4
    assert client.post(f'/api/v1/deliveries/{delivery.pk}/',{'action':'accept','version':4},format='json').status_code==409
    assert client.get(f'/api/v1/deliveries/{delivery.pk}/').json()['incident_open'] is True
    assert client.get(f'/api/v1/campuses/{campus.slug}/runner-summary/').json()['recognized_kobo']==0
    client.force_authenticate(users['outsider']);assert client.get(f'/api/v1/experience/cases/{pk}/').status_code==404
    client.force_authenticate(users['operations']);assert client.post(f'/api/v1/experience/cases/{pk}/',{'action':'resolve','body':'Access restored after checking with security.','version':1},format='json').status_code==200
    delivery.refresh_from_db();assert delivery.state=='assigned' and delivery.version==4
    client.force_authenticate(users['runner']);assert client.post(f'/api/v1/deliveries/{delivery.pk}/',{'action':'accept','version':4},format='json').status_code==200
    with pytest.raises(DatabaseError),transaction.atomic():AuditEvent.objects.all().update(action='rewritten')
    with pytest.raises(DatabaseError),transaction.atomic():SupportCase.objects.filter(pk=pk).update(body='rewritten')
    assert SupportCase.objects.count()==1


def test_support_resolution_is_scoped_independent_and_versioned(setup_delivery):
    users,campus,point,order=setup_delivery;client=APIClient();client.force_authenticate(users['operations'])
    data={'campus':campus.slug,'kind':'support','body':'Please check campus opening information.','key':str(uuid.uuid4())}
    row=client.post('/api/v1/experience/cases/',data,format='json');assert row.status_code==201;url=f"/api/v1/experience/cases/{row.json()['id']}/"
    assert client.post(url,{'action':'resolve','body':'Cannot self review.','version':1},format='json').status_code==403
    other=get_user_model().objects.create_user(username='independent-support-ops');RoleAssignment.objects.create(user=other,campus=campus,role='operations');client.force_authenticate(other)
    assert client.post(url,{'action':'resolve','body':'Checked campus information.','version':2},format='json').status_code==409
    assert client.post(url,{'action':'resolve','body':'Checked campus information.','version':1},format='json').status_code==200
    assert client.post(url,{'action':'message','body':'Late message'},format='json').status_code==409


def test_repeat_order_uses_current_catalogue_and_cannot_copy_reservation(setup_delivery):
    from marketplace.models import Product
    from experience.models import NoticeOutbox
    users,campus,point,order=setup_delivery;client=APIClient();client.force_authenticate(users['customer']);url=f'/api/v1/experience/orders/{order.pk}/repeat/'
    assert not NoticeOutbox.objects.exists()
    assert client.get(url).status_code==409
    record_verified_event(order.payment.reference,'repeat-payment',10000,'NGN')
    product=Product.objects.get(merchant=order.merchant);product.price_kobo=12000;product.save();stock=product.stock
    response=client.get(url);assert response.status_code==200 and response.json()['items'][0]['product']['price_kobo']==12000
    assert response.json()['can_feedback'] is False
    product.refresh_from_db();assert product.stock==stock
    client.force_authenticate(users['outsider']);assert client.get(url).status_code==404
    client.force_authenticate(users['customer']);product.stock=0;product.save();assert client.get(url).json()['items']==[]
    assert len(client.get(url).json()['unavailable'])==1
    assert client.post('/api/v1/experience/feedback/',{'order':str(order.pk),'rating':5},format='json').status_code==403
