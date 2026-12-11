import os,json
from pathlib import Path
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from accounts.models import RoleAssignment
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant,Product
from finance.models import Tariff
from extended.models import ParcelPolicy
from extended.services import save_bundle

@transaction.atomic
def seed():
    if os.getenv('NESTLY_TEST_SEED')!='1' or os.getenv('CI')!='true' or settings.DATABASES['default']['HOST'] not in ('127.0.0.1','localhost'):
        raise RuntimeError('Phase 7 fixtures require an isolated local CI database')
    c=Campus.objects.create(slug='phase7-browser',name='Synthetic Phase 7 campus',active=True,internal_runner_allowed=True)
    users={r:get_user_model().objects.create_user(username='phase7-'+r,password='phase7-test-only') for r in ('customer','recipient','merchant','operations')}
    for role,u in users.items():RoleAssignment.objects.create(user=u,campus=c,role='customer' if role=='recipient' else role)
    point=CollectionPoint.objects.create(campus=c,name='Permitted gate',active=True)
    m=Merchant.objects.create(owner=users['merchant'],campus=c,name='Phase 7 books',active=True,approved=True)
    product=Product.objects.create(merchant=m,name='Lecture supplies',category='academic',price_kobo=15000,stock=200,active=True)
    bundle=save_bundle(users['merchant'],m.pk,'Study Care','care','A catalogue-priced study pack',True,[dict(product=product.pk,quantity=1)])
    Tariff.objects.create(campus=c,mode='saver',enabled=True,fee_kobo=2000,runner_kobo=1500)
    ParcelPolicy.objects.create(campus=c,enabled=True,allowed_contents='Sealed textbooks only',instructions='Declared contents reviewed at permitted gate. No external dispatch authorised.')
    Path('phase7-fixtures.json').write_text(json.dumps(dict(campus=c.slug,bundle=bundle.pk,merchant=m.pk,product=product.pk,point=point.pk)))

if __name__=='__main__':seed()
