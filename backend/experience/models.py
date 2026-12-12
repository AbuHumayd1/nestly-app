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
