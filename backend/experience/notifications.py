"""Transactional in-app outbox; no external delivery service or paid worker."""
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import RoleAssignment
from orders.models import Order,Payment
from delivery.models import DeliveryEvent,Delivery
from extended.models import Gift
from finance.models import Sponsorship,Settlement
from marketplace.models import MerchantApplication
from .models import Notice,NoticeOutbox,SupportCase,CaseMessage

@transaction.atomic
def dispatch(user_id):
    if not get_user_model().objects.filter(pk=user_id,is_active=True).exists():return
    memberships=RoleAssignment.objects.filter(user_id=user_id,campus__active=True).values('campus_id')
    rows=NoticeOutbox.objects.select_for_update(skip_locked=True).filter(recipient_id=user_id,campus_id__in=memberships,dispatched_at=None).order_by('pk')[:100]
    for row in rows:
        Notice.objects.get_or_create(recipient_id=user_id,source_key=row.source_key,defaults={'campus_id':row.campus_id,'title':row.title,'body':row.body,'href':row.href})
        row.dispatched_at=timezone.now();row.save(update_fields=['dispatched_at'])

def enqueue(user_id,campus_id,key,title,body,href):
    if not user_id:return
    # All hrefs are server-generated same-origin routes, never capability tokens.
    if not href.startswith(('/orders?','/delivery','/merchant','/family','/services','/operations','/inbox?','/finance')) or href.startswith('//'):raise ValueError('Invalid notice route')
    NoticeOutbox.objects.get_or_create(recipient_id=user_id,source_key=key,defaults={'campus_id':campus_id,'title':title,'body':body,'href':href})
    # Financial state commits first. Failed dispatch remains recoverable on inbox read.
    transaction.on_commit(lambda:dispatch(user_id),robust=True)

@receiver(post_save,sender=Order,dispatch_uid='experience_order_paid')
def order_paid(sender,instance,**kwargs):
    if instance.state!='paid':return
    payment=Payment.objects.filter(order=instance,state='verified',currency='NGN',amount_kobo=instance.total_kobo).first()
    if not payment:return
    enqueue(instance.customer_id,instance.campus_id,f'order:{instance.pk}:paid','Test payment recorded','Your simulated order payment has been verified.','/orders?order='+str(instance.pk))
    if payment.payer_id and payment.payer_id!=instance.customer_id:enqueue(payment.payer_id,instance.campus_id,f'order:{instance.pk}:family-paid','Family payment recorded','Your simulated family payment has been verified.','/family')

@receiver(post_save,sender=DeliveryEvent,dispatch_uid='experience_delivery_event')
def delivery_event(sender,instance,created,**kwargs):
    if not created:return
    d=Delivery.objects.select_related('order__merchant','runner').get(pk=instance.delivery_id);order=d.order
    recipients={order.customer_id:'/orders?order='+str(order.pk),order.merchant.owner_id:'/merchant'}
    if d.runner_id:recipients[d.runner.user_id]='/delivery'
    gift=Gift.objects.filter(order=order,state='accepted').first()
    if gift:recipients[gift.recipient_id]='/services'
    for user_id,href in recipients.items():enqueue(user_id,order.campus_id,f'delivery-event:{instance.pk}','Delivery update','Delivery status: '+instance.state.replace('_',' ')+'.',href)

@receiver(post_save,sender=SupportCase,dispatch_uid='experience_support_notice')
def support_notice(sender,instance,created,**kwargs):
    if created:
        enqueue(instance.reporter_id,instance.campus_id,f'case:{instance.pk}:opened','Support request opened','Your campus support request has been recorded.',f'/inbox?case={instance.pk}')
        for user_id in RoleAssignment.objects.filter(campus_id=instance.campus_id,role='operations',user__is_active=True).exclude(user_id=instance.reporter_id).values_list('user_id',flat=True):enqueue(user_id,instance.campus_id,f'case:{instance.pk}:opened','Campus support needs review','A new support case needs campus review.','/operations')
    elif instance.state=='resolved':enqueue(instance.reporter_id,instance.campus_id,f'case:{instance.pk}:resolved','Support case resolved','Campus operations has recorded a resolution.',f'/inbox?case={instance.pk}')

@receiver(post_save,sender=CaseMessage,dispatch_uid='experience_support_reply')
def support_reply(sender,instance,created,**kwargs):
    if created and instance.actor_id!=instance.case.reporter_id:enqueue(instance.case.reporter_id,instance.case.campus_id,f'case-message:{instance.pk}','New support reply','There is a new reply on your support case.',f'/inbox?case={instance.case_id}')

@receiver(post_save,sender=Gift,dispatch_uid='experience_gift_notice')
def gift_notice(sender,instance,created,**kwargs):
    if instance.state=='invited':enqueue(instance.recipient_id,instance.bundle.merchant.campus_id,f'gift:{instance.pk}:invited','A Nestly gift invitation','Review the gift and choose whether to accept.','/services')
    elif instance.state=='accepted':enqueue(instance.sender_id,instance.bundle.merchant.campus_id,f'gift:{instance.pk}:accepted','Gift invitation accepted','Your recipient has accepted the invitation.','/services')

@receiver(post_save,sender=Sponsorship,dispatch_uid='experience_family_notice')
def family_notice(sender,instance,**kwargs):
    if instance.state=='invited':enqueue(instance.sponsor_id,instance.order.campus_id,f'family:{instance.pk}:invited','Family order invitation','Review the amount and choose whether to consent.','/family')
    elif instance.state=='consented':enqueue(instance.order.customer_id,instance.order.campus_id,f'family:{instance.pk}:consented','Family consent recorded','Your family sponsor has consented to the order.','/family')

@receiver(post_save,sender=Settlement,dispatch_uid='experience_statement_notice')
def statement_notice(sender,instance,**kwargs):
    if instance.state=='simulated':enqueue(instance.beneficiary_id,instance.campus_id,f'settlement:{instance.pk}:simulated','Simulated statement ready','Your weekly simulation statement is ready. No bank transfer occurred.','/finance')

@receiver(post_save,sender=MerchantApplication,dispatch_uid='experience_merchant_application')
def merchant_notice(sender,instance,created,**kwargs):
    if created:
        for user_id in RoleAssignment.objects.filter(campus_id=instance.campus_id,role='operations',user__is_active=True).values_list('user_id',flat=True):enqueue(user_id,instance.campus_id,f'merchant-application:{instance.pk}:pending','Shop application to review','A campus shop application is awaiting review.','/operations')
    elif instance.state in ['approved','rejected']:enqueue(instance.applicant_id,instance.campus_id,f'merchant-application:{instance.pk}:{instance.state}','Shop application update','Your application is '+instance.state+'.','/merchant')
