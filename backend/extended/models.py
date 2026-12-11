from django.conf import settings
from django.db import models
from django.db.models import Q


class Bundle(models.Model):
    merchant=models.ForeignKey('marketplace.Merchant',on_delete=models.PROTECT)
    name=models.CharField(max_length=160)
    kind=models.CharField(max_length=10,choices=[('packs','Packs'),('care','Care')])
    description=models.CharField(max_length=500,blank=True)
    active=models.BooleanField(default=False)
    version=models.PositiveIntegerField(default=1)


class BundleItem(models.Model):
    bundle=models.ForeignKey(Bundle,on_delete=models.CASCADE,related_name='items')
    product=models.ForeignKey('marketplace.Product',on_delete=models.PROTECT)
    quantity=models.PositiveIntegerField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=['bundle','product'],name='unique_bundle_product'),models.CheckConstraint(condition=Q(quantity__gt=0),name='positive_bundle_quantity')]


class BundleReservation(models.Model):
    order=models.OneToOneField('orders.Order',on_delete=models.PROTECT)
    bundle=models.ForeignKey(Bundle,on_delete=models.PROTECT)
    fingerprint=models.CharField(max_length=64)
    snapshot=models.JSONField()


class Gift(models.Model):
    bundle=models.ForeignKey(Bundle,on_delete=models.PROTECT)
    sender=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='gifts_sent')
    recipient=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='gifts_received')
    key=models.UUIDField()
    snapshot=models.JSONField()
    message=models.CharField(max_length=300,blank=True)
    state=models.CharField(max_length=16,default='invited')
    point=models.ForeignKey('campuses.CollectionPoint',on_delete=models.PROTECT,null=True)
    order=models.OneToOneField('orders.Order',on_delete=models.PROTECT,null=True,related_name='gift')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['sender','key'],name='unique_gift_key')]


class ParcelPolicy(models.Model):
    campus=models.OneToOneField('campuses.Campus',on_delete=models.PROTECT)
    enabled=models.BooleanField(default=False)
    allowed_contents=models.CharField(max_length=1000,blank=True)
    instructions=models.CharField(max_length=1000,blank=True)


class SourcingRequest(models.Model):
    campus=models.ForeignKey('campuses.Campus',on_delete=models.PROTECT)
    customer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='service_requests')
    key=models.UUIDField()
    kind=models.CharField(max_length=10,choices=[('request','Request'),('parcel','Parcel enquiry')])
    description=models.CharField(max_length=500)
    recipient=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name='parcel_enquiries')
    consent=models.CharField(max_length=16,default='not_required')
    merchant=models.ForeignKey('marketplace.Merchant',on_delete=models.PROTECT,null=True)
    state=models.CharField(max_length=16,default='open')
    version=models.PositiveIntegerField(default=1)
    review_note=models.CharField(max_length=500,blank=True)
    policy_snapshot=models.JSONField(default=dict)
    order=models.OneToOneField('orders.Order',on_delete=models.PROTECT,null=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['customer','key'],name='unique_service_request_key')]


class Quote(models.Model):
    request=models.ForeignKey(SourcingRequest,on_delete=models.PROTECT,related_name='quotes')
    revision=models.PositiveIntegerField()
    items=models.JSONField()
    total_kobo=models.PositiveBigIntegerField()
    valid_until=models.DateTimeField()
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['request','revision'],name='unique_quote_revision')]


class ServiceEvent(models.Model):
    campus=models.ForeignKey('campuses.Campus',on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    subject=models.CharField(max_length=100)
    action=models.CharField(max_length=30)
    created_at=models.DateTimeField(auto_now_add=True)
