from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d
class Migration(migrations.Migration):
    initial=True
    dependencies=[migrations.swappable_dependency(settings.AUTH_USER_MODEL),("delivery","0001_initial"),("orders","0001_initial"),("campuses","0001_initial")]
    operations=[
        migrations.CreateModel(name="Tariff",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("mode",models.CharField(choices=[("saver","Saver"),("express","Express"),("scheduled","Scheduled")],max_length=12)),("enabled",models.BooleanField(default=False)),("fee_kobo",models.PositiveBigIntegerField()),("runner_kobo",models.PositiveBigIntegerField()),("commission_bps",models.PositiveIntegerField(default=0)),("campus",models.ForeignKey(on_delete=d.PROTECT,to="campuses.campus"))
        ],options={"constraints":[models.UniqueConstraint(fields=("campus","mode"),name="unique_campus_tariff"),models.CheckConstraint(condition=models.Q(runner_kobo__lte=models.F("fee_kobo"),commission_bps__lte=10000),name="valid_tariff_split")]}),
        migrations.CreateModel(name="DeliveryQuote",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("mode",models.CharField(max_length=12)),("scheduled_for",models.DateTimeField(blank=True,null=True)),("goods_kobo",models.PositiveBigIntegerField()),("fee_kobo",models.PositiveBigIntegerField()),("runner_kobo",models.PositiveBigIntegerField()),("commission_kobo",models.PositiveBigIntegerField()),("order",models.OneToOneField(on_delete=d.PROTECT,related_name="delivery_quote",to="orders.order")),("point",models.ForeignKey(on_delete=d.PROTECT,to="campuses.collectionpoint"))
        ],options={"constraints":[models.CheckConstraint(condition=models.Q(runner_kobo__lte=models.F("fee_kobo"),commission_kobo__lte=models.F("goods_kobo")),name="valid_quote_split")]}),
        migrations.CreateModel(name="Earning",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("merchant_kobo",models.PositiveBigIntegerField()),("runner_kobo",models.PositiveBigIntegerField()),("platform_kobo",models.PositiveBigIntegerField()),("gross_kobo",models.PositiveBigIntegerField()),("created_at",models.DateTimeField(auto_now_add=True)),("order",models.OneToOneField(on_delete=d.PROTECT,to="orders.order")),("runner",models.ForeignKey(on_delete=d.PROTECT,to="delivery.runner"))
        ],options={"constraints":[models.CheckConstraint(condition=models.Q(gross_kobo=models.F("merchant_kobo")+models.F("runner_kobo")+models.F("platform_kobo")),name="balanced_earning")]}),
        migrations.CreateModel(name="Settlement",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("kind",models.CharField(choices=[("runner","Runner"),("merchant","Merchant")],max_length=10)),("period_end",models.DateField()),("amount_kobo",models.PositiveBigIntegerField()),("state",models.CharField(choices=[("draft","Draft"),("approved","Approved simulation"),("simulated","Simulated")],default="draft",max_length=16)),("created_at",models.DateTimeField(auto_now_add=True)),("campus",models.ForeignKey(on_delete=d.PROTECT,to="campuses.campus")),("beneficiary",models.ForeignKey(on_delete=d.PROTECT,to=settings.AUTH_USER_MODEL)),("created_by",models.ForeignKey(on_delete=d.PROTECT,related_name="+",to=settings.AUTH_USER_MODEL)),("approved_by",models.ForeignKey(null=True,on_delete=d.PROTECT,related_name="+",to=settings.AUTH_USER_MODEL))
        ],options={"constraints":[models.UniqueConstraint(fields=("campus","beneficiary","kind","period_end"),name="unique_weekly_settlement")]}),
        migrations.CreateModel(name="SettlementItem",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("kind",models.CharField(max_length=10)),("amount_kobo",models.PositiveBigIntegerField()),("settlement",models.ForeignKey(on_delete=d.PROTECT,related_name="items",to="finance.settlement")),("earning",models.ForeignKey(on_delete=d.PROTECT,to="finance.earning"))
        ],options={"constraints":[models.UniqueConstraint(fields=("earning","kind"),name="earning_settled_once")]})
    ]
