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
