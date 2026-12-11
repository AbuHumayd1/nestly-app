import uuid
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from django.db import close_old_connections, transaction, DatabaseError
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework.exceptions import PermissionDenied, ValidationError
from test_delivery import setup_delivery
from accounts.models import RoleAssignment
from marketplace.models import Product
from orders.services import checkout, record_verified_event, Conflict
from delivery.models import Delivery, Runner, DeliveryEvent
from delivery.services import transition
from finance.models import Tariff, Earning, Refund, JournalTransfer, SettlementItem, RewardPolicy, RewardEntry, ReferralCode, AutomationRun
from finance.refunds import request_refund, review_refund
from finance.automation import automatic_saver, run_scoped
from finance.services import generate_settlements, settlement_action
from finance.reconciliation import reconcile, backfill
from finance.community import invite_sponsor, sponsorship_action, attach_referral


def paid(fixture, count=1, delivered=False):
    users,campus,point,base=fixture
    Tariff.objects.get_or_create(campus=campus,mode="saver",defaults=dict(enabled=True,fee_kobo=2000,runner_kobo=1500,commission_bps=500))
    product=Product.objects.get(merchant=base.merchant)
    runner,_=Runner.objects.get_or_create(user=users["runner"],campus=campus,defaults=dict(verified=True,available=True))
    orders=[]
    for _ in range(count):
        o,_=checkout(users["customer"],campus,[dict(product=product.pk,quantity=1)],uuid.uuid4(),dict(mode="saver",point=point.pk,expected_fee_kobo=2000))
        record_verified_event(o.payment.reference,str(uuid.uuid4()),o.total_kobo,"NGN")
        o.refresh_from_db()
        if delivered:
            d=o.delivery
            for actor,action in (("merchant","prepare"),("merchant","ready"),("operations","assign"),("runner","accept"),("runner","pickup"),("customer","confirm")):
                transition(users[actor],d.pk,action,d.version,runner.pk)
                d.refresh_from_db()
        orders.append(o)
    return orders


def completed_sunday():
    today=timezone.localdate()
    return today-timedelta(days=today.weekday()+1)


def race(fn, values):
    def call(value):
        close_old_connections()
        try:return fn(value)
        finally:close_old_connections()
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(call,values))


@pytest.mark.django_db
def test_partial_refund_api_reconciliation_and_scope(setup_delivery):
    u,c,p,_=setup_delivery
    o=paid(setup_delivery,delivered=True)[0]
    client=APIClient();client.force_authenticate(u["customer"])
    payload=dict(order=str(o.pk),key=str(uuid.uuid4()),amount_kobo=3000,reason="Missing item")
    r=client.post('/api/v1/refunds/',payload,format='json')
    assert r.status_code==200
    pk=r.data['id']
    assert client.post('/api/v1/refunds/',payload,format='json').data['id']==pk
    assert client.post(f'/api/v1/refunds/{pk}/',dict(action='simulate',policy_note='Approved'),format='json').status_code==403
    client.force_authenticate(u["outsider"])
    assert client.get('/api/v1/refunds/').data['results']==[]
    assert client.get(f'/api/v1/refunds/{pk}/receipt.pdf').status_code==404
    assert client.get(f'/api/v1/campuses/{c.slug}/ledger/').status_code==403
    client.force_authenticate(u["operations"])
    body=dict(action="simulate",policy_note="Reviewed missing item; retain delivered stock",stock_decision="retain",allocations=dict(merchant=2500,runner=0,platform=500))
    assert client.post(f'/api/v1/refunds/{pk}/',body,format='json').status_code==200
    assert client.post(f'/api/v1/refunds/{pk}/',body,format='json').status_code==200
    assert reconcile(c)['discrepancy_count']==0
    assert reconcile(c)['balanced']
    assert Product.objects.get(merchant=o.merchant).stock==8  # base order and priced order reserved
    assert Earning.objects.get(order=o).gross_kobo==12000
    assert o.payment.amount_kobo==12000
    for url in (f'/api/v1/refunds/{pk}/receipt.pdf',f'/api/v1/campuses/{c.slug}/finance/ledger.pdf',f'/api/v1/campuses/{c.slug}/finance/reconciliation.pdf'):
        response=client.get(url)
        assert response.status_code==200 and response.content.startswith(b'%PDF-')
        assert response['Cache-Control']=='private, no-store'
    with pytest.raises(Conflict):request_refund(u['customer'],o.pk,uuid.uuid4(),'Too much',10000)


@pytest.mark.django_db
def test_refund_after_allocation_preserves_settlement(setup_delivery):
    u,c,p,_=setup_delivery
    o=paid(setup_delivery,delivered=True)[0]
    Earning.objects.update(created_at=timezone.now()-timedelta(days=8))
    settlements=list(generate_settlements(u['operations'],c,completed_sunday()))
    original={s.pk:s.amount_kobo for s in settlements}
    r=request_refund(u['customer'],o.pk,uuid.uuid4(),'Post-delivery adjustment',2000)
    review_refund(u['operations'],r.pk,'simulate','Reviewed recovery needed','retain',dict(merchant=1500,runner=0,platform=500))
    r.refresh_from_db()
    assert r.merchant_recovery
    assert {s.pk:s.amount_kobo for s in generate_settlements(u['operations'],c,completed_sunday())}==original
    assert reconcile(c)['discrepancy_count']==0
    assert reconcile(c)['balances'][f'receivable:merchant:{o.merchant.owner_id}']==1500


@pytest.mark.django_db
def test_full_refund_stock_and_net_settlement(setup_delivery):
    u,c,p,_=setup_delivery
    o=paid(setup_delivery)[0]
    r=request_refund(u['customer'],o.pk,uuid.uuid4(),'Unprepared full refund')
    review_refund(u['operations'],r.pk,'simulate','Full unprepared return approved','restock')
    assert Product.objects.get(merchant=o.merchant).stock==9
    assert Delivery.objects.get(order=o).state=='cancelled'
    assert reconcile(c)['discrepancy_count']==0
    o=paid(setup_delivery,delivered=True)[0]
    r=request_refund(u['customer'],o.pk,uuid.uuid4(),'Partial adjustment',2000)
    with pytest.raises(Conflict):review_refund(u['operations'],r.pk,'simulate','Cannot restock delivered','restock',dict(merchant=1500,runner=0,platform=500))
    review_refund(u['operations'],r.pk,'simulate','Partial delivered refund','retain',dict(merchant=1500,runner=0,platform=500))
    Earning.objects.update(created_at=timezone.now()-timedelta(days=8))
    rows=list(generate_settlements(u['operations'],c,completed_sunday()))
    assert sorted(s.amount_kobo for s in rows)==[1500,8000]
    assert reconcile(c)['discrepancy_count']==0


@pytest.mark.django_db(transaction=True)
def test_concurrent_requests_reviews_and_immutable_journal(setup_delivery):
    u,c,p,_=setup_delivery
    o=paid(setup_delivery)[0]
    def request(_):
        try:return request_refund(u['customer'],o.pk,uuid.uuid4(),'Full refund').pk
        except Conflict:return None
    results=race(request,[1,2]);assert sum(x is not None for x in results)==1
    pk=next(x for x in results if x)
    def review(_):return review_refund(u['operations'],pk,'simulate','Reviewed full refund','restock').state
    assert race(review,[1,2])==['simulated','simulated']
    assert JournalTransfer.objects.filter(reference=f'refund:{pk}').count()==1
    assert Product.objects.get(merchant=o.merchant).stock==9
    with pytest.raises(DatabaseError), transaction.atomic():
        JournalTransfer.objects.filter(reference=f'refund:{pk}').update(amount_kobo=1)


@pytest.mark.django_db(transaction=True)
def test_concurrent_automatic_batches_and_weekly_generation(setup_delivery):
    u,c,p,_=setup_delivery
    orders=paid(setup_delivery,2)
    for o in orders:
        transition(u['merchant'],o.delivery.pk,'prepare',1)
        transition(u['merchant'],o.delivery.pk,'ready',2)
    result=race(lambda _:automatic_saver(u['operations'],c),[1,2])
    assert sorted(map(len,result))==[0,2]
    assert Delivery.objects.filter(state='assigned').count()==2
    for o in orders:
        d=Delivery.objects.get(order=o)
        transition(u['runner'],d.pk,'accept',4)
        transition(u['runner'],d.pk,'pickup',5)
        transition(u['customer'],d.pk,'confirm',6)
    Earning.objects.update(created_at=timezone.now()-timedelta(days=8))
    race(lambda _:list(generate_settlements(u['operations'],c,completed_sunday())),[1,2])
    assert SettlementItem.objects.count()==4
    from finance.models import Settlement
    s=Settlement.objects.first()
    approver=get_user_model().objects.create_user(username='independent')
    RoleAssignment.objects.create(user=approver,campus=c,role='operations')
    settlement_action(approver,s.pk,'approve')
    def payout(_):
        try:return settlement_action(approver,s.pk,'simulate').state
        except Conflict:return 'conflict'
    assert sorted(race(payout,[1,2]))==['conflict','simulated']
    assert JournalTransfer.objects.filter(reference=f'settlement:{s.pk}').count()==1
    assert reconcile(c)['discrepancy_count']==0


@pytest.mark.django_db
def test_scoped_scheduler_and_singleton_wait(setup_delivery):
    u,c,p,_=setup_delivery
    o=paid(setup_delivery)[0]
    transition(u['merchant'],o.delivery.pk,'prepare',1);transition(u['merchant'],o.delivery.pk,'ready',2)
    assert automatic_saver(u['operations'],c)==[]
    with pytest.raises(Conflict):run_scoped('saver',c.pk,u['outsider'].pk)
    Delivery.objects.filter(order=o).update(updated_at=timezone.now()-timedelta(minutes=11))
    pk=run_scoped('saver',c.pk,u['operations'].pk)
    assert run_scoped('saver',c.pk,u['operations'].pk)==pk
    assert AutomationRun.objects.get(pk=pk).result_count==1
    assert DeliveryEvent.objects.filter(delivery__order=o,action='assign').exists()
    assert reconcile(c)['discrepancy_count']==0


@pytest.mark.django_db
def test_sponsor_consent_and_payment_attribution(setup_delivery):
    u,c,p,o=setup_delivery
    sponsor=u['outsider']
    row=invite_sponsor(u['customer'],o.pk,sponsor.username)
    with pytest.raises(PermissionDenied):sponsorship_action(u['customer'],row.pk,'accept')
    sponsorship_action(sponsor,row.pk,'accept')
    record_verified_event(o.payment.reference,'sponsored',10000,'NGN')
    o.payment.refresh_from_db()
    assert o.payment.payer_id==sponsor.pk
    with pytest.raises(Conflict):sponsorship_action(sponsor,row.pk,'revoke')
    client=APIClient();client.force_authenticate(sponsor)
    response=client.get('/api/v1/sponsorships/statement.pdf')
    assert response.status_code==200 and response.content.startswith(b'%PDF-')
    assert client.get(f'/api/v1/orders/{o.pk}/').status_code==404


@pytest.mark.django_db
def test_rewards_verified_activity_refunds_and_referral_abuse(setup_delivery):
    u,c,p,_=setup_delivery
    RoleAssignment.objects.create(user=u['outsider'],campus=c,role='customer')
    code=ReferralCode.objects.create(user=u['outsider'])
    with pytest.raises(ValidationError):attach_referral(u['outsider'],c,code.code)
    attach_referral(u['customer'],c,code.code)
    assert RewardEntry.objects.count()==0
    RewardPolicy.objects.create(campus=c,enabled=True,order_points=10,referral_points=20)
    o=paid(setup_delivery,delivered=True)[0]
    assert RewardEntry.objects.count()==2
    r=request_refund(u['customer'],o.pk,uuid.uuid4(),'Partial return',1000)
    review_refund(u['operations'],r.pk,'simulate','Reviewed partial delivered refund','retain',dict(merchant=1000,runner=0,platform=0))
    assert RewardEntry.objects.count()==4
    assert sum(RewardEntry.objects.values_list('points',flat=True))==0
    assert reconcile(c)['discrepancy_count']==0


@pytest.mark.django_db
def test_historical_missing_posting_backfill_is_idempotent(setup_delivery):
    u,c,p,o=setup_delivery
    # Historical source record with no journal entry, simulating pre-ledger history.
    from orders.models import Payment, Order
    Order.objects.filter(pk=o.pk).update(state='paid')
    Payment.objects.filter(order=o).update(state='verified',verified_at=timezone.now())
    assert reconcile(c)['discrepancy_count']==1
    assert backfill(c)['discrepancy_count']==0
    assert backfill(c)['postings']==1


@pytest.mark.django_db(transaction=True)
def test_concurrent_sponsor_revocation_and_payment_keeps_attribution_consistent(setup_delivery):
    u,c,p,o=setup_delivery
    row=invite_sponsor(u['customer'],o.pk,u['outsider'].username)
    sponsorship_action(u['outsider'],row.pk,'accept')
    def action(kind):
        try:
            if kind=='revoke':return sponsorship_action(u['outsider'],row.pk,'revoke').state
            return record_verified_event(o.payment.reference,'race-sponsor',10000,'NGN').outcome
        except Conflict:return 'conflict'
    race(action,['revoke','pay'])
    row.refresh_from_db();o.payment.refresh_from_db()
    assert o.payment.payer_id==(u['outsider'].pk if row.state=='accepted' else u['customer'].pk)


@pytest.mark.django_db(transaction=True)
def test_concurrent_circular_referrals_are_rejected(setup_delivery):
    u,c,p,o=setup_delivery
    RoleAssignment.objects.create(user=u['outsider'],campus=c,role='customer')
    a=ReferralCode.objects.create(user=u['customer']);b=ReferralCode.objects.create(user=u['outsider'])
    def attach(pair):
        actor,code=pair
        try:return attach_referral(actor,c,code).pk
        except Conflict:return None
    result=race(attach,[(u['customer'],b.code),(u['outsider'],a.code)])
    assert sum(x is not None for x in result)==1


@pytest.mark.django_db
def test_batch_exclusions_and_scheduler_failure_visibility(setup_delivery):
    u,c,p,o=setup_delivery
    orders=paid(setup_delivery,2)
    for order in orders:
        transition(u['merchant'],order.delivery.pk,'prepare',1)
        transition(u['merchant'],order.delivery.pk,'ready',2)
    from finance.models import DeliveryQuote
    DeliveryQuote.objects.filter(order=orders[0]).update(mode='express')
    p.active=False;p.save()
    assert automatic_saver(u['operations'],c)==[]
    p.active=True;p.save()
    assert automatic_saver(u['operations'],c)==[]  # one Saver still inside wait
    with pytest.raises(Conflict):run_scoped('weekly',c.pk,u['outsider'].pk)
    assert AutomationRun.objects.filter(state='failed',last_error='Conflict',attempts=1).exists()


@pytest.mark.django_db
def test_financial_source_records_and_reward_entries_cannot_be_rewritten(setup_delivery):
    u,c,p,o=setup_delivery
    RewardPolicy.objects.create(campus=c,enabled=True,order_points=10)
    order=paid(setup_delivery,delivered=True)[0]
    for model,query,values in ((Earning,{'order':order},{'merchant_kobo':1}),
                               (RewardEntry,{'order':order},{'points':999})):
        with pytest.raises(DatabaseError),transaction.atomic():model.objects.filter(**query).update(**values)
    with pytest.raises(DatabaseError),transaction.atomic():
        order.payment.__class__.objects.filter(order=order).update(payer=u['outsider'])


def test_scheduled_fanout_is_scoped_and_preserves_retry_slot(settings,monkeypatch):
    from finance.automation import scheduled_finance,run_finance_scope
    settings.NESTLY_FINANCE_SERVICE_ACTORS={"1":7,"2":8}
    queued=[]
    class Queued:
        id="queued"
    def delay(*args):queued.append(args);return Queued()
    monkeypatch.setattr(run_finance_scope,'delay',delay)
    assert scheduled_finance('weekly')==['queued','queued']
    assert [row[1:3] for row in queued]==[(1,7),(2,8)]
    assert queued[0][3]==queued[1][3]
    with pytest.raises(Conflict):run_finance_scope.run('weekly',1,999,queued[0][3])


@pytest.mark.django_db(transaction=True)
def test_reward_recognition_and_referral_claim_share_lock_order(setup_delivery):
    from finance.community import award_activity
    u,c,p,o=setup_delivery
    RoleAssignment.objects.create(user=u['outsider'],campus=c,role='customer')
    a=ReferralCode.objects.create(user=u['customer']);b=ReferralCode.objects.create(user=u['outsider'])
    attach_referral(u['customer'],c,b.code)
    order=paid(setup_delivery,delivered=True)[0]
    RewardPolicy.objects.create(campus=c,enabled=True,order_points=10,referral_points=20)
    def work(kind):
        try:
            with transaction.atomic():
                if kind=='award':award_activity(order)
                else:attach_referral(u['outsider'],c,a.code)
            return 'awarded'
        except Conflict:return 'circular'
    assert sorted(race(work,['award','claim']))==['awarded','circular']
    assert RewardEntry.objects.filter(order=order).count()==2
