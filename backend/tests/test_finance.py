import uuid
from datetime import timedelta
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant,Product
from orders.services import checkout,record_verified_event,Conflict
from delivery.models import Runner,Delivery
from delivery.services import transition,assign_batch
from finance.models import Tariff,Earning,SettlementItem
from finance.services import generate_settlements,settlement_action

@pytest.mark.django_db
def test_priced_batch_and_weekly_settlement():
    U=get_user_model()
    users={r:U.objects.create_user(username=r) for r in ("customer","merchant","runner","operations","approver")}
    campus=Campus.objects.create(name="Finance campus",slug="finance-campus",active=True,internal_runner_allowed=True)
    for role,user in users.items():
        RoleAssignment.objects.create(user=user,campus=campus,role="operations" if role=="approver" else role)
    point=CollectionPoint.objects.create(campus=campus,name="Gate",active=True)
    merchant=Merchant.objects.create(owner=users["merchant"],campus=campus,name="Seller",approved=True,active=True)
    product=Product.objects.create(merchant=merchant,name="Rice",category="eats",price_kobo=10000,stock=10,active=True)
    tariff=Tariff.objects.create(campus=campus,mode="saver",enabled=True,fee_kobo=2000,runner_kobo=1500,commission_bps=500)
    runner=Runner.objects.create(user=users["runner"],campus=campus,verified=True,available=True)
    payload={"mode":"saver","point":point.pk,"expected_fee_kobo":2000}
    lines=[{"product":product.pk,"quantity":1}]
    with pytest.raises(Conflict):
        checkout(users["customer"],campus,lines,uuid.uuid4(),{**payload,"expected_fee_kobo":1})
    rows=[]
    for i in range(2):
        key=uuid.uuid4()
        order,created=checkout(users["customer"],campus,lines,key,payload)
        assert created and order.total_kobo==12000
        assert checkout(users["customer"],campus,lines,key,payload)[0].pk==order.pk
        record_verified_event(order.payment.reference,f"finance-{i}",12000,"NGN")
        delivery=Delivery.objects.get(order=order)
        transition(users["merchant"],delivery.pk,"prepare",1)
        transition(users["merchant"],delivery.pk,"ready",2)
        rows.append(delivery.pk)
    batch=assign_batch(users["operations"],{pk:3 for pk in rows},runner.pk)
    assert Delivery.objects.filter(batch=batch,state="assigned").count()==2
    tariff.commission_bps=900;tariff.save()
    for pk in rows:
        transition(users["runner"],pk,"accept",4)
        transition(users["runner"],pk,"pickup",5)
        transition(users["customer"],pk,"confirm",6)
    batch.refresh_from_db()
    assert not batch.active
    assert Earning.objects.count()==2
    assert all((e.merchant_kobo,e.runner_kobo,e.platform_kobo,e.gross_kobo)==(9500,1500,1000,12000) for e in Earning.objects.all())
    today=timezone.localdate()
    end=today-timedelta(days=today.weekday()+1)
    Earning.objects.update(created_at=timezone.now()-timedelta(days=8))
    rows=list(generate_settlements(users["operations"],campus,end))
    assert sorted(s.amount_kobo for s in rows)==[3000,19000]
    assert SettlementItem.objects.count()==4
    generate_settlements(users["operations"],campus,end)
    assert SettlementItem.objects.count()==4
    with pytest.raises(PermissionDenied):
        settlement_action(users["operations"],rows[0].pk,"approve")
    assert settlement_action(users["approver"],rows[0].pk,"approve").state=="approved"
    assert settlement_action(users["approver"],rows[0].pk,"simulate").state=="simulated"
    with pytest.raises(Conflict):
        settlement_action(users["approver"],rows[0].pk,"simulate")
