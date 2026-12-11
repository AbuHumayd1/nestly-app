from django.conf import settings
from django.db import models

class Merchant(models.Model):
    campus = models.ForeignKey("campuses.Campus", on_delete=models.PROTECT)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    approved = models.BooleanField(default=False)
    featured = models.BooleanField(default=False)
    active = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["campus", "approved", "active"], name="merchant_visibility_idx")]

    def __str__(self):
        return self.name

class Product(models.Model):
    class Category(models.TextChoices):
        EATS = "eats", "Eats"
        ESSENTIALS = "essentials", "Essentials"
        PACKS = "packs", "Packs"
        CARE = "care", "Care"
        ACADEMIC = "academic", "Academic"

    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True, max_length=2000)
    category = models.CharField(max_length=20, choices=Category.choices)
    price_kobo = models.PositiveBigIntegerField()
    stock = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    image = models.ImageField(blank=True, upload_to="products/")

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(price_kobo__gt=0), name="product_positive_price")]
        indexes = [models.Index(fields=["merchant", "active", "category"], name="product_visibility_idx")]

class Nomination(models.Model):
    campus = models.ForeignKey("campuses.Campus", on_delete=models.PROTECT)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=160)
    contact = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["student","campus","name"], name="unique_student_nomination")]


class PreviewCatalogueBatch(models.Model):
    """Private write-once rollout evidence; not registered in admin or public APIs."""
    key = models.CharField(max_length=80, primary_key=True)
    evidence = models.JSONField(editable=False)
    applied_at = models.DateTimeField(auto_now_add=True)
    rolled_back_at = models.DateTimeField(editable=False, null=True)
