import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("campuses", "0001_initial")]
    operations = [
        migrations.CreateModel(name="Merchant", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=160)),
            ("approved", models.BooleanField(default=False)),
            ("active", models.BooleanField(default=False)),
            ("campus", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="campuses.campus")),
            ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
        ], options={"indexes": [models.Index(fields=["campus","approved","active"], name="merchant_visibility_idx")]}),
        migrations.CreateModel(name="Product", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=160)),
            ("description", models.TextField(blank=True, max_length=2000)),
            ("category", models.CharField(choices=[("eats","Eats"),("essentials","Essentials"),("packs","Packs"),("care","Care"),("academic","Academic")], max_length=20)),
            ("price_kobo", models.PositiveBigIntegerField()),
            ("stock", models.PositiveIntegerField(default=0)),
            ("active", models.BooleanField(default=False)),
            ("version", models.PositiveIntegerField(default=1)),
            ("merchant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="products", to="marketplace.merchant")),
        ], options={"indexes":[models.Index(fields=["merchant","active","category"], name="product_visibility_idx")],
                    "constraints":[models.CheckConstraint(condition=models.Q(price_kobo__gt=0), name="product_positive_price")]}),
    ]
