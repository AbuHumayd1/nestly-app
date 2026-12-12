from django.conf import settings
from django.db import models
from django.db.models import Q
import uuid

class Order(models.Model):
    class State(models.TextChoices):
        PENDING="pending","Pending payment"
        PAID="paid","Paid"
        CANCELLED="cancelled","Cancelled"
        EXPIRED="expired","Expired"
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    customer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    merchant=models.ForeignKey("marketplace.Merchant",on_delete=models.PROTECT)
    state=models.CharField(max_length=16,choices=State.choices,default=State.PENDING)
    idempotency_key=models.UUIDField()
    fingerprint=models.CharField(max_length=64)
    total_kobo=models.PositiveBigIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    expires_at=models.DateTimeField()
    paid_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["customer","idempotency_key"],name="unique_checkout_key"),models.CheckConstraint(condition=Q(total_kobo__gt=0),name="order_positive_total")]
        indexes=[models.Index(fields=["state","expires_at"],name="order_expiry_idx")]

class OrderLine(models.Model):
    order=models.ForeignKey(Order,on_delete=models.PROTECT,related_name="lines")
    product=models.ForeignKey("marketplace.Product",on_delete=models.PROTECT)
    name=models.CharField(max_length=160)
    quantity=models.PositiveIntegerField()
    unit_kobo=models.PositiveBigIntegerField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=["order","product"],name="unique_order_product"),models.CheckConstraint(condition=Q(quantity__gt=0,unit_kobo__gt=0),name="line_positive_values")]

class Payment(models.Model):
    class State(models.TextChoices):
        PENDING="pending","Pending"
        VERIFIED="verified","Verified"
        REVIEW="review","Review required"
    order=models.OneToOneField(Order,on_delete=models.PROTECT,related_name="payment")
    reference=models.UUIDField(default=uuid.uuid4,unique=True,editable=False)
    amount_kobo=models.PositiveBigIntegerField()
    currency=models.CharField(max_length=3,default="NGN")
    state=models.CharField(max_length=16,choices=State.choices,default=State.PENDING)
    verified_at=models.DateTimeField(null=True,blank=True)
    payer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name="attributed_payments")

class PaymentEvent(models.Model):
    event_id=models.CharField(max_length=128,unique=True)
    payment=models.ForeignKey(Payment,on_delete=models.PROTECT,related_name="events")
    amount_kobo=models.PositiveBigIntegerField()
    currency=models.CharField(max_length=3)
    outcome=models.CharField(max_length=32)
    created_at=models.DateTimeField(auto_now_add=True)


class GuestPaymentLink(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    order=models.ForeignKey(Order,on_delete=models.PROTECT,related_name='guest_payment_links')
    token_digest=models.CharField(max_length=64,unique=True)
    amount_kobo=models.PositiveBigIntegerField()
    expires_at=models.DateTimeField()
    state=models.CharField(max_length=12,default='active',choices=[('active','Active'),('revoked','Revoked'),('paid','Paid')])
    consumed_key=models.UUIDField(null=True)
    receipt=models.UUIDField(default=uuid.uuid4,editable=False,unique=True)
    created_at=models.DateTimeField(auto_now_add=True)
    paid_at=models.DateTimeField(null=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['order'],condition=Q(state='active'),name='one_active_guest_payment_link'),models.CheckConstraint(condition=Q(amount_kobo__gt=0),name='guest_link_positive_amount'),models.CheckConstraint(condition=Q(state__in=['active','revoked','paid']),name='guest_link_valid_state')]

class GuestPaymentAttribution(models.Model):
    payment=models.OneToOneField(Payment,on_delete=models.PROTECT,related_name='guest_attribution')
    link=models.OneToOneField(GuestPaymentLink,on_delete=models.PROTECT,related_name='attribution')
    amount_kobo=models.PositiveBigIntegerField()
    environment=models.CharField(max_length=16,default='simulation')
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(amount_kobo__gt=0,environment='simulation'),name='guest_attribution_simulation_only')]


class GuestPaymentRevocation(models.Model):
    link=models.OneToOneField(GuestPaymentLink,on_delete=models.PROTECT,related_name='revocation')
    created_at=models.DateTimeField(auto_now_add=True)
