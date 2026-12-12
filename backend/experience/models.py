from django.conf import settings
from django.db import models
from django.db.models import Q

class AuditEvent(models.Model):
    campus=models.ForeignKey('campuses.Campus',on_delete=models.PROTECT)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    action=models.CharField(max_length=40)
    subject=models.CharField(max_length=100)
    details=models.JSONField(default=dict)
    created_at=models.DateTimeField(auto_now_add=True)

class SupportCase(models.Model):
    campus=models.ForeignKey('campuses.Campus',on_delete=models.PROTECT)
    reporter=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    order=models.ForeignKey('orders.Order',on_delete=models.PROTECT,null=True,related_name='support_cases')
    delivery=models.ForeignKey('delivery.Delivery',on_delete=models.PROTECT,null=True)
    key=models.UUIDField()
    kind=models.CharField(max_length=12,choices=[('incident','Delivery incident'),('support','Support'),('dispute','Dispute')])
    body=models.CharField(max_length=1000)
    origin_state=models.CharField(max_length=20,blank=True)
    state=models.CharField(max_length=12,default='open')
    version=models.PositiveIntegerField(default=1)
    resolution=models.CharField(max_length=1000,blank=True)
    resolved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    resolved_at=models.DateTimeField(null=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['reporter','key'],name='support_case_replay'),models.CheckConstraint(condition=Q(state__in=['open','resolved']),name='support_case_valid_state')]
        indexes=[models.Index(fields=['campus','state','kind'],name='case_campus_queue_idx')]

class CaseMessage(models.Model):
    case=models.ForeignKey(SupportCase,on_delete=models.PROTECT,related_name='messages')
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    body=models.CharField(max_length=1000)
    created_at=models.DateTimeField(auto_now_add=True)


class CampusControl(models.Model):
    campus=models.OneToOneField('campuses.Campus',on_delete=models.PROTECT)
    version=models.PositiveIntegerField(default=1)


class NoticeOutbox(models.Model):
    # Queue IDs deliberately have no FK locks on financial source transactions.
    recipient_id=models.PositiveBigIntegerField()
    campus_id=models.PositiveBigIntegerField()
    source_key=models.CharField(max_length=128)
    title=models.CharField(max_length=120)
    body=models.CharField(max_length=240)
    href=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    dispatched_at=models.DateTimeField(null=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['recipient_id','source_key'],name='notice_outbox_source_once')]
        indexes=[models.Index(fields=['recipient_id','dispatched_at'],name='notice_outbox_pending_idx')]

class Notice(models.Model):
    recipient=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    campus=models.ForeignKey('campuses.Campus',on_delete=models.PROTECT)
    source_key=models.CharField(max_length=128)
    title=models.CharField(max_length=120)
    body=models.CharField(max_length=240)
    href=models.CharField(max_length=240)
    created_at=models.DateTimeField(auto_now_add=True)
    read_at=models.DateTimeField(null=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['recipient','source_key'],name='notice_source_once')]
        indexes=[models.Index(fields=['recipient','read_at','created_at'],name='notice_inbox_idx')]

class Feedback(models.Model):
    order=models.OneToOneField('orders.Order',on_delete=models.PROTECT)
    author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    rating=models.PositiveSmallIntegerField()
    body=models.CharField(max_length=500,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(rating__gte=1,rating__lte=5),name='feedback_rating_range')]
