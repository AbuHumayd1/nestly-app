import os
import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
django.setup()
from django.db.models import Count
from orders.models import Order,Payment
from marketplace.models import Product
orders=Order.objects.filter(campus__slug="checkout-load")
count=orders.count()
assert count>=500, "Insufficient completed checkouts"
assert not orders.exclude(state="cancelled").exists(), "Unreleased reservation"
assert Payment.objects.filter(order__in=orders,state="pending",amount_kobo=125000).count()==count
assert not orders.annotate(n=Count("lines")).exclude(n=1).exists()
assert not Product.objects.filter(merchant__campus__slug="checkout-load").exclude(stock=100000).exists(), "Inventory imbalance"
print(f"Checkout integrity: {count} cancelled orders, matching payments, fully restored stock")
