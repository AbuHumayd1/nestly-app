from django.db import models

class Campus(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    active = models.BooleanField(default=False)
    external_delivery_allowed = models.BooleanField(default=False)
    internal_runner_allowed = models.BooleanField(default=False)
    def __str__(self):
        return self.name

class CollectionPoint(models.Model):
    campus = models.ForeignKey(Campus, on_delete=models.PROTECT, related_name="collection_points")
    name = models.CharField(max_length=200)
    active = models.BooleanField(default=False)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["campus", "name"], name="unique_campus_collection_point")]
