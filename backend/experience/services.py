from django.db import transaction
from django.contrib.auth import get_user_model
from datetime import timedelta
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from accounts.permissions import has_campus_role
from accounts.models import RoleAssignment
from campuses.models import Campus
from orders.models import Order
from orders.services import Conflict
from delivery.models import Delivery
from extended.models import Gift
from .models import SupportCase,AuditEvent,CaseMessage

def log(campus,actor,action,subject,details=None):
    return AuditEvent.objects.create(campus_id=campus,actor=actor,action=action,subject=subject,details=details or {})

def cases_for(user):
    from django.db.models import Q
    if not user.is_authenticated or not user.is_active:return SupportCase.objects.none()
    campus_ids=RoleAssignment.objects.filter(user=user,role='operations',campus__active=True).values('campus_id')
    memberships=RoleAssignment.objects.filter(user=user,campus__active=True).values('campus_id')
    return SupportCase.objects.filter(Q(campus_id__in=campus_ids)|Q(reporter=user,campus_id__in=memberships)).select_related('campus').order_by('-created_at','-pk')

def owns_order(user,order):
    if has_campus_role(user,order.campus_id,'operations'):return True
    if has_campus_role(user,order.campus_id,'customer'):
        if order.customer_id==user.pk or Gift.objects.filter(order=order,recipient=user,state='accepted').exists():return True
    if order.merchant.owner_id==user.pk and has_campus_role(user,order.campus_id,'merchant'):return True
    return Delivery.objects.filter(order=order,runner__user=user).exists() and has_campus_role(user,order.campus_id,'runner')

@transaction.atomic
def open_case(user,data):
    campus=get_object_or_404(Campus.objects.select_for_update(),slug=data['campus'],active=True)
    get_object_or_404(get_user_model().objects.select_for_update(),pk=user.pk,is_active=True)
    if not RoleAssignment.objects.filter(user=user,campus=campus).exists():raise PermissionDenied()
    old=SupportCase.objects.filter(reporter=user,key=data['key']).first()
    order=None;delivery=None
    if data.get('delivery'):
        delivery=get_object_or_404(Delivery.objects.select_for_update().select_related('order__merchant'),pk=data['delivery'],order__campus=campus)
        order=delivery.order
    elif data.get('order'):order=get_object_or_404(Order.objects.select_related('merchant'),pk=data['order'],campus=campus)
    if order and not owns_order(user,order):raise PermissionDenied()
    if data.get('order') and order and str(order.pk)!=str(data['order']):raise ValidationError('Delivery and order do not match.')
    if old:
        if (old.campus_id,old.order_id,old.delivery_id,old.kind,old.body)!=(campus.pk,order.pk if order else None,delivery.pk if delivery else None,data['kind'],data['body']):raise Conflict('Request key already used.')
        return old,False
    if SupportCase.objects.filter(reporter=user,state='open').count()>=20 or SupportCase.objects.filter(reporter=user,created_at__gte=timezone.now()-timedelta(days=1)).count()>=100:raise Conflict('Support request limit reached; follow up on an existing case.')
    if data['kind']=='incident':
        if not delivery or delivery.state not in ['assigned','accepted','picked_up']:raise Conflict('An assigned or collected delivery is required for an incident.')
        if SupportCase.objects.filter(delivery=delivery,kind='incident',state='open').exists():raise Conflict('This delivery already has an open incident.')
    row=SupportCase.objects.create(campus=campus,reporter=user,order=order,delivery=delivery,key=data['key'],kind=data['kind'],body=data['body'],origin_state=delivery.state if delivery else '')
    log(campus.pk,user,'case.open',f'case:{row.pk}',{'kind':row.kind,'delivery':row.delivery_id});return row,True

@transaction.atomic
def resolve_case(user,pk,version,note):
    row=get_object_or_404(SupportCase.objects.select_for_update(),pk=pk)
    if not has_campus_role(user,row.campus_id,'operations') or row.reporter_id==user.pk:raise PermissionDenied('Independent campus operations resolution required.')
    if row.version!=version or row.state!='open':raise Conflict('Case changed; refresh before resolving.')
    if not note.strip():raise ValidationError('Explain the resolution.')
    row.state='resolved';row.resolution=note.strip();row.resolved_by=user;row.resolved_at=timezone.now();row.version+=1
    row.save(update_fields=['state','resolution','resolved_by','resolved_at','version'])
    log(row.campus_id,user,'case.resolve',f'case:{row.pk}',{'version':row.version});return row


@transaction.atomic
def message_case(user,pk,body):
    row=get_object_or_404(cases_for(user).select_for_update(of=('self',)),pk=pk)
    if row.state!='open':raise Conflict('This case is resolved; open a new case if further help is needed.')
    if row.messages.count()>=100:raise Conflict('Message limit reached; contact campus operations.')
    return CaseMessage.objects.create(case=row,actor=user,body=body)
