"""Synthetic Phase 5/6 browser fixtures. Never run on a hosted database."""
import os,json,uuid
from datetime import timedelta
from pathlib import Path
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from accounts.models import RoleAssignment
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant,Product
from orders.services import checkout,record_verified_event
from delivery.models import Runner
from delivery.services import transition
from finance.models import Tariff,RewardPolicy
from finance.models import Earning
from django.utils import timezone


@transaction.atomic
def seed():
    if os.getenv("NESTLY_TEST_SEED")!="1" or os.getenv("CI")!="true" or settings.DATABASES["default"]["HOST"] not in ("127.0.0.1","localhost"):
        raise RuntimeError("Phase 6 fixtures require an isolated local CI database")
    c=Campus.objects.create(slug="phase6-browser",name="Synthetic Phase 6 campus",active=True,internal_runner_allowed=True)
    users={r:get_user_model().objects.create_user(username="phase6-"+r,password="phase6-test-only") for r in ("customer","merchant","runner","operations","reviewer","sponsor")}
    for role,u in users.items():
        if role!="sponsor":RoleAssignment.objects.create(user=u,campus=c,role="operations" if role=="reviewer" else role)
    p=CollectionPoint.objects.create(campus=c,name="Main gate",active=True)
    m=Merchant.objects.create(owner=users["merchant"],campus=c,name="Synthetic seller",approved=True,active=True)
    product=Product.objects.create(merchant=m,name="Test lunch",category="eats",price_kobo=10000,stock=100,active=True)
    Runner.objects.create(user=users["runner"],campus=c,available=True,verified=True)
    Tariff.objects.create(campus=c,mode="saver",enabled=True,fee_kobo=2000,runner_kobo=1500,commission_bps=500)
    RewardPolicy.objects.create(campus=c,enabled=True,order_points=10,referral_points=20)
    orders={}
    for label in ("refund","sponsored","batch1","batch2","settlement"):
        o,_=checkout(users["customer"],c,[dict(product=product.pk,quantity=1)],uuid.uuid4(),dict(mode="saver",point=p.pk,expected_fee_kobo=2000))
        orders[label]=str(o.pk)
        if label!="sponsored":
            record_verified_event(o.payment.reference,"phase6-"+label,o.total_kobo,"NGN")
            if label.startswith("batch"):
                transition(users["merchant"],o.delivery.pk,"prepare",1)
                transition(users["merchant"],o.delivery.pk,"ready",2)
            if label=="settlement":
                d=o.delivery
                runner=Runner.objects.get(campus=c)
                for actor,action in (("merchant","prepare"),("merchant","ready"),("operations","assign"),("runner","accept"),("runner","pickup"),("customer","confirm")):
                    transition(users[actor],d.pk,action,d.version,runner.pk)
                    d.refresh_from_db()
                Earning.objects.filter(order=o).update(created_at=timezone.now()-timedelta(days=8))
    Path("phase6-fixtures.json").write_text(json.dumps({"campus":c.slug,"orders":orders}))


if __name__=="__main__":seed()
