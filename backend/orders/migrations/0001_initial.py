import uuid
from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d
class Migration(migrations.Migration):
    initial=True
    dependencies=[migrations.swappable_dependency(settings.AUTH_USER_MODEL),("marketplace","0002_images_nominations")]
    operations=[
        migrations.CreateModel(name="Order",fields=[
            ("id",models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
            ("state",models.CharField(choices=[("pending","Pending payment"),("paid","Paid"),("cancelled","Cancelled"),("expired","Expired")],default="pending",max_length=16)),
            ("idempotency_key",models.UUIDField()),("fingerprint",models.CharField(max_length=64)),
            ("total_kobo",models.PositiveBigIntegerField()),("created_at",models.DateTimeField(auto_now_add=True)),("expires_at",models.DateTimeField()),("paid_at",models.DateTimeField(blank=True,null=True)),
            ("customer",models.ForeignKey(on_delete=d.PROTECT,to=settings.AUTH_USER_MODEL)),("campus",models.ForeignKey(on_delete=d.PROTECT,to="campuses.campus")),("merchant",models.ForeignKey(on_delete=d.PROTECT,to="marketplace.merchant"))
        ],options={"constraints":[models.UniqueConstraint(fields=("customer","idempotency_key"),name="unique_checkout_key"),models.CheckConstraint(condition=models.Q(total_kobo__gt=0),name="order_positive_total")],"indexes":[models.Index(fields=["state","expires_at"],name="order_expiry_idx")]}),
        migrations.CreateModel(name="OrderLine",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("name",models.CharField(max_length=160)),("quantity",models.PositiveIntegerField()),("unit_kobo",models.PositiveBigIntegerField()),
            ("order",models.ForeignKey(on_delete=d.PROTECT,related_name="lines",to="orders.order")),("product",models.ForeignKey(on_delete=d.PROTECT,to="marketplace.product"))
        ],options={"constraints":[models.UniqueConstraint(fields=("order","product"),name="unique_order_product"),models.CheckConstraint(condition=models.Q(quantity__gt=0,unit_kobo__gt=0),name="line_positive_values")]}),
        migrations.CreateModel(name="Payment",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("reference",models.UUIDField(default=uuid.uuid4,editable=False,unique=True)),("amount_kobo",models.PositiveBigIntegerField()),("currency",models.CharField(default="NGN",max_length=3)),("state",models.CharField(choices=[("pending","Pending"),("verified","Verified"),("review","Review required")],default="pending",max_length=16)),("verified_at",models.DateTimeField(blank=True,null=True)),
            ("order",models.OneToOneField(on_delete=d.PROTECT,related_name="payment",to="orders.order"))
        ]),
        migrations.CreateModel(name="PaymentEvent",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("event_id",models.CharField(max_length=128,unique=True)),("amount_kobo",models.PositiveBigIntegerField()),("currency",models.CharField(max_length=3)),("outcome",models.CharField(max_length=32)),("created_at",models.DateTimeField(auto_now_add=True)),("payment",models.ForeignKey(on_delete=d.PROTECT,related_name="events",to="orders.payment"))
        ])
    ]
