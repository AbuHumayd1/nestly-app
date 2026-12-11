import os
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
django.setup()
from django.contrib.auth import get_user_model
from campuses.models import Campus
from marketplace.models import Merchant, Product

def seed():
    if os.environ.get("NESTLY_TEST_SEED") != "1":
        raise RuntimeError("Synthetic fixtures require explicit opt-in")
    campus,_=Campus.objects.get_or_create(slug="load-test",defaults={"name":"Synthetic load campus","active":True})
    user,_=get_user_model().objects.get_or_create(username="synthetic-load-merchant")
    merchant,_=Merchant.objects.get_or_create(campus=campus,owner=user,name="Synthetic seller",defaults={"approved":True,"active":True})
    if not Product.objects.filter(merchant=merchant).exists():
        Product.objects.bulk_create([Product(merchant=merchant,name=f"Rice {i}",category="eats",price_kobo=125000,stock=100,active=True) for i in range(240)])

if __name__=="__main__":
    seed()
