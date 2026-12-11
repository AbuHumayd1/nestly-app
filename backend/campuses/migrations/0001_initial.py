from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name="Campus", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=200)),
            ("slug", models.SlugField(unique=True)),
            ("active", models.BooleanField(default=False)),
            ("external_delivery_allowed", models.BooleanField(default=False)),
            ("internal_runner_allowed", models.BooleanField(default=False)),
        ]),
        migrations.CreateModel(name="CollectionPoint", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=200)),
            ("active", models.BooleanField(default=False)),
            ("campus", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="collection_points", to="campuses.campus")),
        ], options={"constraints": [models.UniqueConstraint(fields=("campus", "name"), name="unique_campus_collection_point")]}),
    ]
