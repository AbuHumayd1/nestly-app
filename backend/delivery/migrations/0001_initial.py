from django.conf import settings
from django.db import migrations,models
import django.db.models.deletion as d
class Migration(migrations.Migration):
    initial=True
    dependencies=[migrations.swappable_dependency(settings.AUTH_USER_MODEL),("orders","0001_initial"),("campuses","0001_initial")]
    operations=[
        migrations.CreateModel(name="Runner",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("verified",models.BooleanField(default=False)),("available",models.BooleanField(default=False)),("created_at",models.DateTimeField(auto_now_add=True)),
            ("user",models.ForeignKey(on_delete=d.PROTECT,to=settings.AUTH_USER_MODEL)),("campus",models.ForeignKey(on_delete=d.PROTECT,to="campuses.campus"))
        ],options={"constraints":[models.UniqueConstraint(fields=("user","campus"),name="unique_runner_campus")]}),
        migrations.CreateModel(name="Delivery",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("state",models.CharField(choices=[("requested","Requested"),("preparing","Preparing"),("ready","Ready"),("assigned","Assigned"),("accepted","Accepted"),("picked_up","Picked up"),("delivered","Delivered"),("exception","Exception"),("cancelled","Cancelled")],default="requested",max_length=20)),("version",models.PositiveIntegerField(default=1)),("created_at",models.DateTimeField(auto_now_add=True)),("updated_at",models.DateTimeField(auto_now=True)),
            ("order",models.OneToOneField(on_delete=d.PROTECT,related_name="delivery",to="orders.order")),("point",models.ForeignKey(on_delete=d.PROTECT,to="campuses.collectionpoint")),("runner",models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,to="delivery.runner"))
        ],options={"constraints":[models.UniqueConstraint(fields=("runner",),condition=models.Q(state__in=["assigned","accepted","picked_up","exception"],runner__isnull=False),name="one_active_delivery_runner")]}),
        migrations.CreateModel(name="DeliveryEvent",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("action",models.CharField(max_length=24)),("state",models.CharField(max_length=20)),("note",models.CharField(blank=True,max_length=300)),("created_at",models.DateTimeField(auto_now_add=True)),
            ("delivery",models.ForeignKey(on_delete=d.PROTECT,related_name="events",to="delivery.delivery")),("actor",models.ForeignKey(on_delete=d.PROTECT,to=settings.AUTH_USER_MODEL))
        ])
    ]
