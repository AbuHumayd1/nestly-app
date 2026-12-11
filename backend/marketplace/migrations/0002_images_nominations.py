from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
class Migration(migrations.Migration):
    dependencies=[("marketplace","0001_initial"),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.AddField(model_name="product",name="image",field=models.ImageField(blank=True,upload_to="products/")),
        migrations.AddField(model_name="merchant",name="featured",field=models.BooleanField(default=False)),
        migrations.CreateModel(name="Nomination",fields=[
            ("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),
            ("name",models.CharField(max_length=160)),
            ("contact",models.CharField(max_length=200,blank=True)),
            ("created_at",models.DateTimeField(auto_now_add=True)),
            ("campus",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to="campuses.campus")),
            ("student",models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,to=settings.AUTH_USER_MODEL)),
        ],options={"constraints":[models.UniqueConstraint(fields=("student","campus","name"),name="unique_student_nomination")]}),
    ]
