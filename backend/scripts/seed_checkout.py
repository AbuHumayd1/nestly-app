import os,json
from pathlib import Path
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.contrib.auth import SESSION_KEY,BACKEND_SESSION_KEY,HASH_SESSION_KEY
from django.middleware.csrf import _get_new_csrf_string
from django.db import transaction
from accounts.models import RoleAssignment
from campuses.models import Campus
from marketplace.models import Merchant,Product

def seed():
    if os.getenv("NESTLY_TEST_SEED")!="1" or os.getenv("CI")!="true" or settings.DATABASES["default"]["HOST"] not in ("127.0.0.1","localhost"):
        raise RuntimeError("Checkout fixtures restricted to isolated local CI")
    U=get_user_model()
    fixtures=[]
    with transaction.atomic():
        campus=Campus.objects.create(slug="checkout-load",name="Synthetic checkout campus",active=True)
        owner=U.objects.create_user(username="checkout-load-owner")
        merchants=[Merchant.objects.create(owner=owner,campus=campus,name=f"Checkout seller {i}",approved=True,active=True) for i in range(20)]
        products=[Product.objects.create(merchant=m,name=f"Checkout item {i}",category="eats",price_kobo=125000,stock=100000,active=True) for i,m in enumerate(merchants)]
        for i in range(100):
            user=U.objects.create_user(username=f"checkout-load-buyer-{i}")
            RoleAssignment.objects.create(user=user,campus=campus,role="customer")
            session=SessionStore()
            session[SESSION_KEY]=str(user.pk)
            session[BACKEND_SESSION_KEY]="django.contrib.auth.backends.ModelBackend"
            session[HASH_SESSION_KEY]=user.get_session_auth_hash()
            session.create()
            fixtures.append({"session":session.session_key,"csrf":_get_new_csrf_string(),"product":products[i%len(products)].pk})
    path=Path("checkout-fixtures.json")
    path.write_text(json.dumps(fixtures))
    path.chmod(0o600)
if __name__=="__main__":
    seed()
