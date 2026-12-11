from django.conf import settings
from django.db import models
from django.db.models import Q,F

class Tariff(models.Model):
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    mode=models.CharField(max_length=12,choices=[("saver","Saver"),("express","Express"),("scheduled","Scheduled")])
    enabled=models.BooleanField(default=False)
    fee_kobo=models.PositiveBigIntegerField()
    runner_kobo=models.PositiveBigIntegerField()
    commission_bps=models.PositiveIntegerField(default=0)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["campus","mode"],name="unique_campus_tariff"),models.CheckConstraint(condition=Q(runner_kobo__lte=F("fee_kobo"),commission_bps__lte=10000),name="valid_tariff_split")]

class DeliveryQuote(models.Model):
    order=models.OneToOneField("orders.Order",on_delete=models.PROTECT,related_name="delivery_quote")
    point=models.ForeignKey("campuses.CollectionPoint",on_delete=models.PROTECT)
    mode=models.CharField(max_length=12)
    scheduled_for=models.DateTimeField(null=True,blank=True)
    goods_kobo=models.PositiveBigIntegerField()
    fee_kobo=models.PositiveBigIntegerField()
    runner_kobo=models.PositiveBigIntegerField()
    commission_kobo=models.PositiveBigIntegerField()
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(runner_kobo__lte=F("fee_kobo"),commission_kobo__lte=F("goods_kobo")),name="valid_quote_split")]

class Earning(models.Model):
    order=models.OneToOneField("orders.Order",on_delete=models.PROTECT)
    runner=models.ForeignKey("delivery.Runner",on_delete=models.PROTECT)
    merchant_kobo=models.PositiveBigIntegerField()
    runner_kobo=models.PositiveBigIntegerField()
    platform_kobo=models.PositiveBigIntegerField()
    gross_kobo=models.PositiveBigIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(gross_kobo=F("merchant_kobo")+F("runner_kobo")+F("platform_kobo")),name="balanced_earning")]

class Settlement(models.Model):
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    beneficiary=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    kind=models.CharField(max_length=10,choices=[("runner","Runner"),("merchant","Merchant")])
    period_end=models.DateField()
    amount_kobo=models.PositiveBigIntegerField()
    state=models.CharField(max_length=16,default="draft",choices=[("draft","Draft"),("approved","Approved simulation"),("simulated","Simulated")])
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+")
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+",null=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["campus","beneficiary","kind","period_end"],name="unique_weekly_settlement")]

class SettlementItem(models.Model):
    settlement=models.ForeignKey(Settlement,on_delete=models.PROTECT,related_name="items")
    earning=models.ForeignKey(Earning,on_delete=models.PROTECT)
    kind=models.CharField(max_length=10)
    amount_kobo=models.PositiveBigIntegerField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=["earning","kind"],name="earning_settled_once")]

class JournalTransfer(models.Model):
    reference=models.CharField(max_length=160,unique=True)
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    order=models.ForeignKey("orders.Order",on_delete=models.PROTECT,null=True,blank=True)
    debit=models.CharField(max_length=100)
    credit=models.CharField(max_length=100)
    amount_kobo=models.PositiveBigIntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    def save(self,*args,**kwargs):
        if not self._state.adding:
            raise ValueError("Journal postings are immutable; post a correction.")
        return super().save(*args,**kwargs)
    def delete(self,*args,**kwargs):
        raise ValueError("Journal postings are immutable.")
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(amount_kobo__gt=0)&~Q(debit=F("credit")),name="valid_journal_transfer")]

class Refund(models.Model):
    order=models.ForeignKey("orders.Order",on_delete=models.PROTECT,related_name="refunds")
    key=models.UUIDField()
    amount_kobo=models.PositiveBigIntegerField()
    reason=models.CharField(max_length=300)
    state=models.CharField(max_length=16,default="requested",choices=[("requested","Requested"),("simulated","Simulated"),("rejected","Rejected")])
    requested_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+")
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="+",null=True)
    created_at=models.DateTimeField(auto_now_add=True)
    reviewed_at=models.DateTimeField(null=True)
    policy_note=models.CharField(max_length=300,blank=True)
    stock_decision=models.CharField(max_length=16,default="retain")
    merchant_kobo=models.PositiveBigIntegerField(default=0)
    runner_kobo=models.PositiveBigIntegerField(default=0)
    platform_kobo=models.PositiveBigIntegerField(default=0)
    merchant_recovery=models.BooleanField(default=False)
    runner_recovery=models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["order","key"],name="unique_refund_key"),models.CheckConstraint(condition=Q(amount_kobo__gt=0),name="positive_refund_amount")]

class AutomationRun(models.Model):
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    kind=models.CharField(max_length=16)
    key=models.CharField(max_length=40)
    state=models.CharField(max_length=16,default="pending")
    result_count=models.PositiveIntegerField(default=0)
    attempts=models.PositiveIntegerField(default=0)
    last_error=models.CharField(max_length=300,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["campus","kind","key"],name="unique_automation_run")]

class ReconciliationReview(models.Model):
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    reference=models.CharField(max_length=160)
    kind=models.CharField(max_length=40)
    note=models.CharField(max_length=300)
    created_at=models.DateTimeField(auto_now_add=True)

class Sponsorship(models.Model):
    order=models.OneToOneField("orders.Order",on_delete=models.PROTECT,related_name="sponsorship")
    sponsor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    state=models.CharField(max_length=16,default="invited")
    created_at=models.DateTimeField(auto_now_add=True)
    consented_at=models.DateTimeField(null=True)

class CommunityEvent(models.Model):
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    subject=models.CharField(max_length=100)
    action=models.CharField(max_length=40)
    created_at=models.DateTimeField(auto_now_add=True)

class RewardPolicy(models.Model):
    campus=models.OneToOneField("campuses.Campus",on_delete=models.PROTECT)
    enabled=models.BooleanField(default=False)
    order_points=models.PositiveIntegerField(default=0)
    referral_points=models.PositiveIntegerField(default=0)

class ReferralCode(models.Model):
    import uuid
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    code=models.UUIDField(default=uuid.uuid4,unique=True,editable=False)

class Referral(models.Model):
    customer=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="referral")
    referrer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="referrals")
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    qualifying_order=models.OneToOneField("orders.Order",on_delete=models.PROTECT,null=True)
    created_at=models.DateTimeField(auto_now_add=True)

class RewardEntry(models.Model):
    order=models.ForeignKey("orders.Order",on_delete=models.PROTECT)
    beneficiary=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    kind=models.CharField(max_length=20)
    points=models.IntegerField()
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=["order","beneficiary","kind"],name="unique_reward_entry")]

class Ambassador(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    campus=models.ForeignKey("campuses.Campus",on_delete=models.PROTECT)
    state=models.CharField(max_length=16,default="applied")
    reviewed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name="+")
    class Meta:
        constraints=[models.UniqueConstraint(fields=["user","campus"],name="unique_ambassador_campus")]
