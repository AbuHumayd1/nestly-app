from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("marketplace", "0002_images_nominations")]

    operations = [
        migrations.CreateModel(
            name="PreviewCatalogueBatch",
            fields=[
                ("key", models.CharField(max_length=80, primary_key=True, serialize=False)),
                ("evidence", models.JSONField(editable=False)),
                ("applied_at", models.DateTimeField(auto_now_add=True)),
                ("rolled_back_at", models.DateTimeField(editable=False, null=True)),
            ],
        ),
    ]
