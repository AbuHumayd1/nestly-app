import hashlib,hmac,json,uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import RoleAssignment
from campuses.models import Campus
from marketplace.models import Merchant,Product
from orders.models import Order,PaymentEvent
from orders.services import checkout,Conflict,expire_one
from orders.services import checkout_for_campus,cancel

def market():
    U=get_user_model()
    owner=U.objects.create_user(username="owner")
    users=[U.objects.create_user(username=f"buyer{i}") for i in range(2)]
    campus=Campus.objects.create(name="Order campus",slug="order-campus",active=True)
    for u in users: RoleAssignment.objects.create(user=u,campus=campus,role="customer")
    merchant=Merchant.objects.create(owner=owner,campus=campus,name="Shop",approved=True,active=True)
    product=Product.objects.create(merchant=merchant,name="Rice",category="eats",price_kobo=150000,stock=2,active=True)
    return users,campus,product

@pytest.mark.django_db
def test_checkout_idempotency_cancellation():
    users,campus,p=market()
    c=APIClient(); c.force_authenticate(users[0])
    payload={"campus":campus.slug,"idempotency_key":str(uuid.uuid4()),"lines":[{"product":p.pk,"quantity":1}],"total_kobo":1}
    res=c.post("/api/v1/orders/",payload,format="json")
    assert res.status_code==201 and res.data["total_kobo"]==150000
    oid=res.data["id"]
    assert c.post("/api/v1/orders/",payload,format="json").status_code==200
    payload["lines"][0]["quantity"]=2
    assert c.post("/api/v1/orders/",payload,format="json").status_code==409
    p.refresh_from_db(); assert p.stock==1
    c.force_authenticate(users[1]); assert c.get(f"/api/v1/orders/{oid}/").status_code==404
    c.force_authenticate(users[0])
    assert "delivery_fee_kobo" not in c.get(f"/api/v1/orders/{oid}/").data
    for _ in range(2): assert c.post(f"/api/v1/orders/{oid}/").status_code==200
    p.refresh_from_db(); assert p.stock==2


@pytest.mark.django_db
def test_replay_rechecks_current_campus_membership_and_preserves_lines():
    users,campus,p=market();key=uuid.uuid4();lines=[dict(product=p.pk,quantity=1)]
    order,_=checkout_for_campus(users[0],campus.slug,lines,key)
    replay,created=checkout_for_campus(users[0],campus.slug,lines,key)
    assert not created and replay.pk==order.pk
    assert replay.response_lines==[dict(product_id=p.pk,name=p.name,quantity=1,unit_kobo=150000)]
    RoleAssignment.objects.filter(user=users[0],campus=campus,role='customer').delete()
    from rest_framework.exceptions import PermissionDenied
    with pytest.raises(PermissionDenied):checkout_for_campus(users[0],campus.slug,lines,key)


@pytest.mark.django_db
def test_api_entry_preserves_priced_delivery_snapshot():
    users,campus,p=market()
    from campuses.models import CollectionPoint
    from finance.models import Tariff
    campus.internal_runner_allowed=True;campus.save()
    point=CollectionPoint.objects.create(campus=campus,name='Gate',active=True)
    Tariff.objects.create(campus=campus,mode='saver',enabled=True,fee_kobo=2000,runner_kobo=1500)
    key=uuid.uuid4();lines=[dict(product=p.pk,quantity=1)]
    option=dict(mode='saver',point=point.pk,expected_fee_kobo=2000)
    order,created=checkout_for_campus(users[0],campus.slug,lines,key,option)
    assert created and order.total_kobo==152000
    assert order.delivery_quote.point_id==point.pk
    Tariff.objects.filter(campus=campus).update(fee_kobo=4000)
    c=APIClient(); c.force_authenticate(users[0])
    detail=c.get(f"/api/v1/orders/{order.pk}/")
    assert detail.status_code==200 and detail.data["delivery_fee_kobo"]==2000
    assert detail.data["total_kobo"]==152000
    c.force_authenticate(users[1])
    assert c.get(f"/api/v1/orders/{order.pk}/").status_code==404
    assert checkout_for_campus(users[0],campus.slug,lines,key,option)[0].pk==order.pk


@pytest.mark.django_db(transaction=True)
def test_concurrent_api_entry_replays_same_committed_order():
    users,campus,p=market();key=uuid.uuid4();lines=[dict(product=p.pk,quantity=1)]
    def reserve(_):
        close_old_connections()
        try:return checkout_for_campus(users[0],campus.slug,lines,key)[0].pk
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:result=list(pool.map(reserve,[1,2]))
    assert result[0]==result[1]
    p.refresh_from_db();assert p.stock==1
    assert Order.objects.filter(customer=users[0],idempotency_key=key).count()==1


@pytest.mark.django_db(transaction=True)
def test_concurrent_multi_product_cancellation_restores_once():
    users,campus,p=market()
    other=Product.objects.create(merchant=p.merchant,name='Other',category='eats',price_kobo=10000,stock=2,active=True)
    lines=[dict(product=other.pk,quantity=1),dict(product=p.pk,quantity=1)]
    orders=[checkout(users[i],campus,lines,uuid.uuid4())[0] for i in range(2)]
    def release(pair):
        user,order=pair;close_old_connections()
        try:return cancel(order.pk,user).state
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:assert list(pool.map(release,zip(users,orders)))==['cancelled','cancelled']
    cancel(orders[0].pk,users[0])
    p.refresh_from_db();other.refresh_from_db()
    assert p.stock==other.stock==2

@pytest.mark.django_db
def test_signed_payment_and_late_event(monkeypatch):
    users,campus,p=market()
    order,_=checkout(users[0],campus,[{"product":p.pk,"quantity":1}],uuid.uuid4())
    c=APIClient(); url="/api/v1/payments/test/webhook/"
    monkeypatch.delenv("NESTLY_TEST_PAYMENT_SECRET",raising=False)
    assert c.post(url,{},format="json").status_code==404
    monkeypatch.setenv("NESTLY_TEST_PAYMENT_SECRET","test-secret")
    def send(event,amount,ref=order.payment.reference):
        body=json.dumps({"event_id":event,"reference":str(ref),"amount_kobo":amount,"currency":"NGN"})
        signature=hmac.new(b"test-secret",body.encode(),hashlib.sha256).hexdigest()
        return c.post(url,body,content_type="application/json",HTTP_X_NESTLY_SIGNATURE=signature)
    assert c.post(url,{},format="json").status_code==403
    assert send("bad",1).data["outcome"]=="amount_or_currency_mismatch"
    assert send("ok",150000).data["outcome"]=="verified"
    assert send("ok",150000).data["outcome"]=="verified"
    assert PaymentEvent.objects.count()==2
    assert send("ok",1).status_code==409
    order.refresh_from_db(); assert order.state=="paid"
    other,_=checkout(users[1],campus,[{"product":p.pk,"quantity":1}],uuid.uuid4())
    Order.objects.filter(pk=other.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert expire_one(other.pk)
    assert not expire_one(other.pk)
    assert send("late",150000,other.payment.reference).data["outcome"]=="late_payment_review"
    p.refresh_from_db(); assert p.stock==1
    c.force_authenticate(users[0])
    reconciliation=f"/api/v1/campuses/{campus.slug}/reconciliation/"
    assert c.get(reconciliation).status_code==403
    RoleAssignment.objects.create(user=users[0],campus=campus,role="operations")
    assert c.get(reconciliation).data["review_count"]==2

@pytest.mark.django_db(transaction=True)
def test_concurrent_checkout_prevents_overselling():
    users,campus,p=market()
    def attempt(u):
        close_old_connections()
        try:
            checkout(u,campus,[{"product":p.pk,"quantity":2}],uuid.uuid4())
            return "ok"
        except Conflict:
            return "conflict"
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(attempt,users))
    assert sorted(outcomes)==["conflict","ok"]
    p.refresh_from_db(); assert p.stock==0
    assert Order.objects.count()==1

@pytest.mark.django_db(transaction=True)
def test_concurrent_payment_cancellation_and_replay():
    from orders.services import cancel,record_verified_event
    users,campus,p=market()
    order,_=checkout(users[0],campus,[{"product":p.pk,"quantity":1}],uuid.uuid4())
    ref=order.payment.reference
    def pay():
        return record_verified_event(ref,"race-event",150000,"NGN").outcome
    def stop():
        try:
            return cancel(order.pk,users[0]).state
        except Conflict:
            return "conflict"
    def run(fn):
        close_old_connections()
        try:
            return fn()
        finally:
            close_old_connections()
    with ThreadPoolExecutor(max_workers=3) as pool:
        results=list(pool.map(run,[pay,pay,stop]))
    order.refresh_from_db()
    p.refresh_from_db()
    assert PaymentEvent.objects.filter(event_id="race-event").count()==1
    assert results[0]==results[1]
    if order.state=="paid":
        assert p.stock==1 and results==["verified","verified","conflict"]
    else:
        assert order.state=="cancelled" and p.stock==2
        assert results==["late_payment_review","late_payment_review","cancelled"]

@pytest.mark.django_db(transaction=True)
def test_expiry_sweep_restores_only_due_reservations():
    from orders.expiry import sweep
    users,campus,p=market()
    first,_=checkout(users[0],campus,[{"product":p.pk,"quantity":1}],uuid.uuid4())
    second,_=checkout(users[1],campus,[{"product":p.pk,"quantity":1}],uuid.uuid4())
    Order.objects.filter(pk=first.pk).update(expires_at=timezone.now()-timedelta(seconds=1))
    assert sweep()==1
    assert sweep()==0
    first.refresh_from_db(); second.refresh_from_db(); p.refresh_from_db()
    assert first.state=="expired" and second.state=="pending" and p.stock==1

@pytest.mark.django_db
def test_order_history_preview_is_private_and_uses_order_line_snapshot(django_assert_num_queries):
    users,campus,product=market()
    other=Product.objects.create(merchant=product.merchant,name="Puff puff",category="eats",
                                 price_kobo=12000,stock=4,active=True)
    order,_=checkout(users[0],campus,[{"product":product.pk,"quantity":2},
                                      {"product":other.pk,"quantity":3}],uuid.uuid4())
    Product.objects.filter(pk__in=[product.pk,other.pk]).update(name="Renamed after reservation")
    client=APIClient()
    assert client.get("/api/v1/orders/").status_code in (401,403)
    client.force_authenticate(users[0])
    with django_assert_num_queries(2):
        listing=client.get("/api/v1/orders/")
    assert listing.status_code==200
    row,=listing.data["results"]
    assert row["id"]==str(order.pk) and row["merchant_name"]=="Shop"
    assert row["item_name"]==order.lines.order_by("pk").first().name
    assert row["item_name"] in {"Rice","Puff puff"} and row["other_items"]==1
    assert not {"customer","payment_reference","lines"}.intersection(row)
    client.force_authenticate(users[1])
    assert client.get("/api/v1/orders/").data["results"]==[]
