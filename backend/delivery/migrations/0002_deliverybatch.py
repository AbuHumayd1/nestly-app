from django.db import migrations,models
import django.db.models.deletion as d
class Migration(migrations.Migration):
    dependencies=[("delivery","0001_initial")]
    operations=[
        migrations.CreateModel(name="DeliveryBatch",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("active",models.BooleanField(default=True)),("created_at",models.DateTimeField(auto_now_add=True)),
            ("runner",models.ForeignKey(on_delete=d.PROTECT,to="delivery.runner")),("point",models.ForeignKey(on_delete=d.PROTECT,to="campuses.collectionpoint"))
        ],options={"constraints":[models.UniqueConstraint(fields=("runner",),condition=models.Q(active=True),name="one_active_batch_runner")]}),
        migrations.AddField(model_name="delivery",name="batch",field=models.ForeignKey(blank=True,null=True,on_delete=d.PROTECT,to="delivery.deliverybatch")),
        migrations.RemoveConstraint(model_name="delivery",name="one_active_delivery_runner"),
        migrations.AddConstraint(model_name="delivery",constraint=models.UniqueConstraint(fields=("runner",),condition=models.Q(state__in=["assigned","accepted","picked_up","exception"],runner__isnull=False,batch__isnull=True),name="one_active_delivery_runner"))
    ]
