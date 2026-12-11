from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d
class Migration(migrations.Migration):
    dependencies=[("finance","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name="JournalTransfer",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("reference",models.CharField(max_length=160,unique=True)),("debit",models.CharField(max_length=100)),("credit",models.CharField(max_length=100)),("amount_kobo",models.PositiveBigIntegerField()),("created_at",models.DateTimeField(auto_now_add=True)),("campus",models.ForeignKey(on_delete=d.PROTECT,to="campuses.campus")),("order",models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,to="orders.order"))
        ],options={"constraints":[models.CheckConstraint(condition=models.Q(amount_kobo__gt=0)&~models.Q(debit=models.F("credit")),name="valid_journal_transfer")]}),
        migrations.CreateModel(name="Refund",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("key",models.UUIDField()),("amount_kobo",models.PositiveBigIntegerField()),("reason",models.CharField(max_length=300)),("state",models.CharField(choices=[("requested","Requested"),("simulated","Simulated"),("rejected","Rejected")],default="requested",max_length=16)),("created_at",models.DateTimeField(auto_now_add=True)),("reviewed_at",models.DateTimeField(null=True)),("order",models.ForeignKey(on_delete=d.PROTECT,related_name="refunds",to="orders.order")),("requested_by",models.ForeignKey(on_delete=d.PROTECT,related_name="+",to=settings.AUTH_USER_MODEL)),("reviewed_by",models.ForeignKey(null=True,on_delete=d.PROTECT,related_name="+",to=settings.AUTH_USER_MODEL))
        ],options={"constraints":[models.UniqueConstraint(fields=("order","key"),name="unique_refund_key"),models.CheckConstraint(condition=models.Q(amount_kobo__gt=0),name="positive_refund_amount")]})
    ]
