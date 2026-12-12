from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus
from orders.services import Conflict
from .models import Merchant,MerchantApplication,MerchantHours
from .cache import invalidate_public_catalogue

@transaction.atomic
def apply(user,data):
    if not user.is_active:raise PermissionDenied()
    campus=get_object_or_404(Campus.objects.select_for_update(),slug=data['campus'],active=True)
    get_object_or_404(get_user_model().objects.select_for_update(),pk=user.pk,is_active=True)
    old=MerchantApplication.objects.filter(applicant=user,key=data['key']).first()
    if old:
        if (old.campus_id,old.name,old.kind)!=(campus.pk,data['name'],data['kind']):raise Conflict('Request key already used.')
        return old,False
    if MerchantApplication.objects.filter(applicant=user,campus=campus,kind=data['kind'],state='pending').exists():raise Conflict('Your request is already awaiting review.')
    if Merchant.objects.filter(owner=user,campus=campus,name=data['name']).exists():raise Conflict('This shop is already assigned.')
    return MerchantApplication.objects.create(applicant=user,campus=campus,key=data['key'],name=data['name'],kind=data['kind']),True

@transaction.atomic
def review(user,pk,action,note=''):
    initial=get_object_or_404(MerchantApplication,pk=pk)
    Campus.objects.select_for_update().get(pk=initial.campus_id)
    row=MerchantApplication.objects.select_for_update().get(pk=pk)
    if not has_campus_role(user,row.campus_id,'operations') or row.applicant_id==user.pk:raise PermissionDenied('Independent campus operations review required.')
    target='approved' if action=='approve' else 'rejected'
    if row.state==target:return row
    if row.state!='pending':raise Conflict('Request already reviewed.')
    applicant=get_user_model().objects.select_for_update().get(pk=row.applicant_id)
    if not applicant.is_active or not Campus.objects.filter(pk=row.campus_id,active=True).exists():raise Conflict('Account or campus is inactive.')
    if target=='approved':
        row.merchant=Merchant.objects.create(owner=applicant,campus_id=row.campus_id,name=row.name,kind=row.kind,approved=True,active=True)
        RoleAssignment.objects.get_or_create(user=applicant,campus_id=row.campus_id,role='merchant')
    elif not note.strip():raise Conflict('Provide a reason so the applicant can follow up.')
    row.state=target;row.reviewer=user;row.note=note.strip();row.reviewed_at=timezone.now();row.save(update_fields=['state','merchant','reviewer','note','reviewed_at'])
    invalidate_public_catalogue();return row

@transaction.atomic
def update_shop(user,pk,data):
    from .views import owned_merchant
    owned_merchant(type('OwnerRequest',(),{'user':user})(),pk)
    row=Merchant.objects.select_for_update().get(pk=pk)
    if row.version!=data.pop('version'):raise Conflict('Shop settings changed; refresh before saving.')
    hours=data.pop('hours',None)
    for key,value in data.items():setattr(row,key,value)
    row.version+=1;row.save(update_fields=[*data.keys(),'version'])
    if hours is not None:
        row.hours.all().delete();MerchantHours.objects.bulk_create([MerchantHours(merchant=row,**slot) for slot in hours])
    invalidate_public_catalogue();return row
