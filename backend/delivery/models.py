from django.conf import settings
from django.db import models
from django.db.models import Q

class Runner(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    verified=models.BooleanField(default=False)
    available=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["user","campus"],name="unique_runner_campus")]

class DeliveryBatch(models.Model):
    runner=models.ForeignKey(Runner,on_delete=models.PROTECT)
    point=models.ForeignKey("campuses.CollectionPoint",on_delete=models.PROTECT)
    active=models.BooleanField(default=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["runner"],condition=Q(active=True),name="one_active_batch_runner")]

class Delivery(models.Model):
    class State(models.TextChoices):
        REQUESTED="requested","Requested"
        PREPARING="preparing","Preparing"
        READY="ready","Ready"
        ASSIGNED="assigned","Assigned"
        ACCEPTED="accepted","Accepted"
        PICKED_UP="picked_up","Picked up"
        DELIVERED="delivered","Delivered"
        EXCEPTION="exception","Exception"
        CANCELLED="cancelled","Cancelled"
    order=models.OneToOneField("orders.Order",on_delete=models.PROTECT,related_name="delivery")
    point=models.ForeignKey("campuses.CollectionPoint",on_delete=models.PROTECT)
    runner=models.ForeignKey(Runner,on_delete=models.PROTECT,null=True,blank=True)
    batch=models.ForeignKey(DeliveryBatch,on_delete=models.PROTECT,null=True,blank=True)
    state=models.CharField(max_length=20,choices=State.choices,default=State.REQUESTED)
    version=models.PositiveIntegerField(default=1)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["runner"],condition=Q(state__in=["assigned","accepted","picked_up","exception"],runner__isnull=False,batch__isnull=True),name="one_active_delivery_runner")]

class DeliveryEvent(models.Model):
    delivery=models.ForeignKey(Delivery,on_delete=models.PROTECT,related_name="events")
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    action=models.CharField(max_length=24)
    state=models.CharField(max_length=20)
    note=models.CharField(max_length=300,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
