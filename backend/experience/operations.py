from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q,F,Count,Sum,Avg,ExpressionWrapper,DurationField
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus,CollectionPoint
from marketplace.models import Merchant,MerchantApplication
from marketplace.cache import invalidate_public_catalogue
from orders.models import Order,OrderLine
from orders.services import Conflict
from delivery.models import Runner,Delivery
from finance.models import Earning,Refund
from finance.pdf import pdf_document,money
from .models import CampusControl,AuditEvent,SupportCase
from .services import log
from .views import PrivateView,StrictInput,Pages

def campus_for(user,slug,write=False):
    campus=get_object_or_404(Campus,slug=slug,active=True)
    if not has_campus_role(user,campus.pk,'operations') and (write or not has_campus_role(user,campus.pk,'executive')):raise PermissionDenied()
    return campus
class Scope(PrivateView):
    def get(self,request):
        roles=RoleAssignment.objects.filter(user=request.user,campus__active=True,role__in=['operations','executive']).select_related('campus')
        rows={}
        for r in roles:
            entry=rows.setdefault(r.campus_id,{'id':r.campus_id,'name':r.campus.name,'slug':r.campus.slug,'can_manage':False})
            if r.role=='operations':entry['can_manage']=True
        return Response({'results':list(rows.values())})

def profile(campus):
    control=CampusControl.objects.filter(campus=campus).first()
    return {'name':campus.name,'slug':campus.slug,'version':control.version if control else 0,'internal_runner_allowed':campus.internal_runner_allowed,'external_delivery_allowed':campus.external_delivery_allowed,'points':list(campus.collection_points.order_by('name').values('id','name','active')[:200])}
class PointInput(StrictInput):
    id=serializers.IntegerField(min_value=1,required=False);name=serializers.CharField(max_length=200);active=serializers.BooleanField()
class CampusInput(StrictInput):
    version=serializers.IntegerField(min_value=0);name=serializers.CharField(max_length=200,required=False);internal_runner_allowed=serializers.BooleanField(required=False);external_delivery_allowed=serializers.BooleanField(required=False);points=PointInput(many=True,max_length=50,required=False);reason=serializers.CharField(min_length=3,max_length=300)
    def validate_points(self,rows):
        ids=[r['id'] for r in rows if 'id' in r]
        if len(set(ids))!=len(ids) or len({r['name'] for r in rows})!=len(rows):raise serializers.ValidationError('Collection point identities/names must be unique.')
        return rows
class CampusProfile(PrivateView):
    def get(self,request,slug):return Response(profile(campus_for(request.user,slug)))
    @transaction.atomic
    def patch(self,request,slug):
        campus=campus_for(request.user,slug,True);campus=Campus.objects.select_for_update().get(pk=campus.pk)
        s=CampusInput(data=request.data);s.is_valid(raise_exception=True);data=s.validated_data;control=CampusControl.objects.filter(campus=campus).first();version=control.version if control else 0
        if data['version']!=version:raise Conflict('Campus settings changed; refresh before saving.')
        before=profile(campus)
        for field in ['name','internal_runner_allowed','external_delivery_allowed']:
            if field in data:setattr(campus,field,data[field])
        campus.save(update_fields=['name','internal_runner_allowed','external_delivery_allowed'])
        for row in data.get('points',[]):
            pk=row.get('id');other=CollectionPoint.objects.filter(campus=campus,name=row['name'])
            if pk:
                point=get_object_or_404(CollectionPoint,pk=pk,campus=campus)
                if other.exclude(pk=pk).exists():raise Conflict('Collection point name already exists.')
                point.name=row['name'];point.active=row['active'];point.save(update_fields=['name','active'])
            elif other.exists():raise Conflict('Collection point already exists; refresh first.')
            else:
                if campus.collection_points.count()>=200:raise Conflict('Collection point limit reached.')
                CollectionPoint.objects.create(campus=campus,name=row['name'],active=row['active'])
        if control:control.version=version+1;control.save(update_fields=['version'])
        else:CampusControl.objects.create(campus=campus,version=1)
        after=profile(campus);log(campus.pk,request.user,'campus.update',f'campus:{campus.pk}',{'before':before,'after':after,'reason':data['reason']});invalidate_public_catalogue();return Response(after)

def summary(campus,days=7):
    since=timezone.now()-timedelta(days=days);orders=Order.objects.filter(campus=campus,created_at__gte=since)
    deliveries=Delivery.objects.filter(order__campus=campus,created_at__gte=since)
    fulfilled=deliveries.filter(state='delivered').aggregate(duration=Avg(ExpressionWrapper(F('updated_at')-F('created_at'),output_field=DurationField())))['duration']
    earned=Earning.objects.filter(order__campus=campus,created_at__gte=since).aggregate(gross=Sum('gross_kobo',default=0),runner=Sum('runner_kobo',default=0),merchant=Sum('merchant_kobo',default=0))
    refunds=Refund.objects.filter(order__campus=campus,state='simulated',reviewed_at__gte=since).aggregate(n=Sum('amount_kobo',default=0))['n']
    return {'campus':campus.name,'days':days,'orders':orders.count(),'paid_orders':orders.filter(state='paid',payment__state='verified',payment__amount_kobo=F('total_kobo'),payment__currency='NGN').count(),'order_states':dict(orders.values('state').annotate(n=Count('pk')).values_list('state','n')),'delivery_states':dict(deliveries.values('state').annotate(n=Count('pk')).values_list('state','n')),'mean_fulfilment_minutes':round(fulfilled.total_seconds()/60,1) if fulfilled else None,'active_merchants':Merchant.objects.filter(campus=campus,approved=True,active=True).count(),'pending_merchants':MerchantApplication.objects.filter(campus=campus,state='pending').count(),'verified_online_runners':Runner.objects.filter(campus=campus,verified=True,available=True,user__is_active=True,user__role_assignments__campus=campus,user__role_assignments__role='runner').distinct().count(),'open_support':SupportCase.objects.filter(campus=campus,state='open').count(),'recognized_gross_kobo':earned['gross'],'recognized_runner_kobo':earned['runner'],'recognized_merchant_kobo':earned['merchant'],'simulated_refunds_kobo':refunds,'environment':'simulation'}
class Dashboard(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);days=serializers.ChoiceField(choices=['7','30','90']).run_validation(request.query_params.get('days','7'));return Response(summary(campus,int(days)))
class OrderMonitor(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);rows=Order.objects.filter(campus=campus).select_related('merchant','payment','delivery').order_by('-created_at','id')
        state=request.query_params.get('state','')
        if state:rows=rows.filter(state=serializers.ChoiceField(choices=Order.State.values).run_validation(state))
        pager=Pages();data=[]
        for o in pager.paginate_queryset(rows,request):
            delivery=getattr(o,'delivery',None);data.append({'id':str(o.pk),'state':o.state,'merchant':o.merchant.name,'created_at':o.created_at,'total_kobo':o.total_kobo,'delivery':delivery.state if delivery else None})
        return pager.get_paginated_response(data)
class MerchantControlInput(StrictInput):
    version=serializers.IntegerField(min_value=1);active=serializers.BooleanField();reason=serializers.CharField(min_length=3,max_length=300)
class Merchants(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);rows=Merchant.objects.filter(campus=campus).order_by('name','id').values('id','name','kind','approved','active','version');pager=Pages();return pager.get_paginated_response(list(pager.paginate_queryset(rows,request)))
class MerchantControl(PrivateView):
    @transaction.atomic
    def patch(self,request,slug,pk):
        campus=campus_for(request.user,slug,True);row=get_object_or_404(Merchant.objects.select_for_update(),pk=pk,campus=campus)
        if row.owner_id==request.user.pk:raise PermissionDenied('Independent shop moderation required.')
        s=MerchantControlInput(data=request.data);s.is_valid(raise_exception=True);d=s.validated_data
        if row.version!=d['version']:raise Conflict('Shop changed; refresh first.')
        if not row.approved:raise Conflict('A reviewed merchant application is required before activation.')
        before=row.active;row.active=d['active'];row.version+=1;row.save(update_fields=['active','version']);log(campus.pk,request.user,'merchant.active',f'merchant:{pk}',{'before':before,'active':row.active,'reason':d['reason']});invalidate_public_catalogue();return Response({'id':row.pk,'active':row.active,'version':row.version})
class RunnerEnroll(StrictInput):
    username=serializers.CharField(max_length=150);reason=serializers.CharField(min_length=3,max_length=300)
class RunnerManagement(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);rows=Runner.objects.filter(campus=campus).select_related('user').order_by('id');pager=Pages();return pager.get_paginated_response([{'id':r.pk,'username':r.user.username,'verified':r.verified,'available':r.available,'active':r.user.is_active} for r in pager.paginate_queryset(rows,request)])
    @transaction.atomic
    def post(self,request,slug):
        campus=campus_for(request.user,slug,True);Campus.objects.select_for_update().get(pk=campus.pk);s=RunnerEnroll(data=request.data);s.is_valid(raise_exception=True);user=get_object_or_404(get_user_model().objects.select_for_update(),username=s.validated_data['username'],is_active=True)
        if user.pk==request.user.pk:raise PermissionDenied('Independent runner enrolment required.')
        role,granted=RoleAssignment.objects.get_or_create(user=user,campus=campus,role='runner');runner,created=Runner.objects.get_or_create(user=user,campus=campus)
        if created or granted:log(campus.pk,request.user,'runner.enrol',f'runner:{runner.pk}',{'reason':s.validated_data['reason']})
        return Response({'id':runner.pk,'verified':runner.verified,'available':runner.available},status=201 if created else 200)
class Audit(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);rows=AuditEvent.objects.filter(campus=campus).order_by('-pk').values('id','action','subject','details','created_at');pager=Pages();return pager.get_paginated_response(list(pager.paginate_queryset(rows,request)))
class Reconciliation(PrivateView):
    def get(self,request,slug):
        from finance.reconciliation import reconcile
        return Response(reconcile(campus_for(request.user,slug)))
class ExecutiveReport(PrivateView):
    def get(self,request,slug):
        campus=campus_for(request.user,slug);data=summary(campus,30)
        rows=[['Orders (30 days)',data['orders']],['Verified paid orders',data['paid_orders']],['Active merchants',data['active_merchants']],['Open support cases',data['open_support']],['Recognised gross',money(data['recognized_gross_kobo'])],['Simulated refunds',money(data['simulated_refunds_kobo'])]]
        return pdf_document('Campus executive report',f'NST-EXEC-{campus.pk}',[('Campus',campus.name),('Period','Last 30 days'),('Environment','Simulation — not a bank statement')],['Measure','Recorded value'],rows,note='Simulation only. No live payments or payouts. Operational totals do not replace a source-backed reconciliation.')
