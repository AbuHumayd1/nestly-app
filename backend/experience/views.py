from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.permissions import has_campus_role
from campuses.models import Campus
from marketplace.views import Pages
from marketplace.merchant_views import StrictInput
from finance.models import Earning,Refund,Settlement
from delivery.models import Runner,Delivery
from .models import CaseMessage
from .services import cases_for,open_case,resolve_case,message_case

class PrivateView(APIView):
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs);response['Cache-Control']='private, no-store';return response

class CaseInput(StrictInput):
    campus=serializers.SlugField(max_length=100);key=serializers.UUIDField();kind=serializers.ChoiceField(choices=['incident','support','dispute'])
    body=serializers.CharField(min_length=3,max_length=1000);order=serializers.UUIDField(required=False);delivery=serializers.IntegerField(min_value=1,required=False)

def case_data(row,details=False,viewer=None):
    result={'id':row.pk,'campus':row.campus.slug,'kind':row.kind,'body':row.body,'order':str(row.order_id) if row.order_id else None,'delivery':row.delivery_id,'origin_state':row.origin_state,'state':row.state,'version':row.version,'resolution':row.resolution,'created_at':row.created_at}
    result['can_resolve']=bool(viewer and row.reporter_id!=viewer.pk and has_campus_role(viewer,row.campus_id,'operations'))
    if details:result['messages']=[{'id':message.pk,'body':message.body,'created_at':message.created_at,'from_reporter':message.actor_id==row.reporter_id} for message in row.messages.order_by('pk')]
    return result
class CaseFilter(StrictInput):
    campus=serializers.SlugField(max_length=100,required=False)
    state=serializers.ChoiceField(choices=['open','resolved'],required=False)
    kind=serializers.ChoiceField(choices=['support','dispute','incident'],required=False)
    order=serializers.UUIDField(required=False)
    page=serializers.IntegerField(min_value=1,required=False)
class Cases(PrivateView):
    def get(self,request):
        filters=CaseFilter(data=request.query_params.dict());filters.is_valid(raise_exception=True);data=filters.validated_data;rows=cases_for(request.user)
        if data.get('campus'):rows=rows.filter(campus__slug=data['campus'])
        for field in ['state','kind','order']:
            if field in data:rows=rows.filter(**{field:data[field]})
        if data.get('state')=='open':rows=rows.order_by('created_at','pk')
        pager=Pages();return pager.get_paginated_response([case_data(r,viewer=request.user) for r in pager.paginate_queryset(rows,request)])
    def post(self,request):
        s=CaseInput(data=request.data);s.is_valid(raise_exception=True);row,created=open_case(request.user,s.validated_data);return Response(case_data(row,viewer=request.user),status=201 if created else 200)
class CaseAction(StrictInput):
    action=serializers.ChoiceField(choices=['message','resolve']);body=serializers.CharField(min_length=3,max_length=1000);version=serializers.IntegerField(min_value=1,required=False)
class CaseDetail(PrivateView):
    def get(self,request,pk):return Response(case_data(get_object_or_404(cases_for(request.user),pk=pk),True,request.user))
    def post(self,request,pk):
        row=get_object_or_404(cases_for(request.user),pk=pk);s=CaseAction(data=request.data);s.is_valid(raise_exception=True);data=s.validated_data
        if data['action']=='resolve':row=resolve_case(request.user,pk,data.get('version'),data['body'])
        else:message_case(request.user,pk,data['body'])
        return Response(case_data(row,True,request.user))
class RunnerSummary(PrivateView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,'runner'):raise PermissionDenied()
        runner=Runner.objects.filter(user=request.user,campus=campus).first()
        earned=Earning.objects.filter(runner__user=request.user,order__campus=campus).aggregate(n=Sum('runner_kobo',default=0))['n']
        reversals=Refund.objects.filter(order__earning__runner__user=request.user,order__campus=campus,state='simulated').aggregate(n=Sum('runner_kobo',default=0))['n']
        settlements=Settlement.objects.filter(beneficiary=request.user,campus=campus,kind='runner')
        settled=settlements.filter(state='simulated').aggregate(n=Sum('amount_kobo',default=0))['n'];net=earned-reversals
        return Response({'registered':runner is not None,'verified':bool(runner and runner.verified),'available':bool(runner and runner.available),'active_assignments':Delivery.objects.filter(runner=runner,state__in=['assigned','accepted','picked_up','exception']).count() if runner else 0,'recognized_kobo':net,'settled_simulation_kobo':settled,'outstanding_kobo':max(0,net-settled),'recovery_kobo':max(0,settled-net),'environment':'simulation','statements':list(settlements.order_by('-period_end','-pk').values('id','period_end','amount_kobo','state')[:12])})
