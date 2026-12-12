from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    pass

class RoleAssignment(models.Model):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "Customer"
        MERCHANT = "merchant", "Merchant"
        RUNNER = "runner", "Runner"
        OPERATIONS = "operations", "Operations"
        EXECUTIVE = "executive", "Executive (read only)"
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="role_assignments")
    campus = models.ForeignKey("campuses.Campus", on_delete=models.PROTECT)
    role = models.CharField(max_length=20, choices=Role.choices)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "campus", "role"], name="unique_campus_role")]
