from django.db.models import F,Sum,Exists,OuterRef
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.permissions import has_campus_role
from campuses.models import Campus
from orders.models import Order,OrderLine
from orders.services import Conflict
from delivery.models import Delivery
from delivery.services import transition
from finance.models import Earning,Refund
from .models import Merchant,MerchantApplication
from .views import owned_merchant,Pages
from .trading import is_accepting
from .merchant_services import apply,review,update_shop

class MerchantPrivate(APIView):
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs);response['Cache-Control']='private, no-store';return response

class StrictInput(serializers.Serializer):
    def to_internal_value(self,data):
        if not isinstance(data,dict) or set(data)-set(self.fields):raise serializers.ValidationError({'non_field_errors':['Unexpected fields.']})
        return super().to_internal_value(data)
class ApplyInput(StrictInput):
    campus=serializers.SlugField(max_length=100);name=serializers.CharField(max_length=160);kind=serializers.ChoiceField(choices=['eats','care','supplier']);key=serializers.UUIDField()
class HoursInput(StrictInput):
    day=serializers.IntegerField(min_value=0,max_value=6);opens_at=serializers.TimeField();closes_at=serializers.TimeField()
    def validate(self,data):
        if data['opens_at']==data['closes_at']:raise serializers.ValidationError('Hours must have distinct opening/closing times; disable scheduling for always open.')
        return data
class ShopInput(StrictInput):
    version=serializers.IntegerField(min_value=1);name=serializers.CharField(max_length=160,required=False);description=serializers.CharField(max_length=500,allow_blank=True,required=False)
    accepting_orders=serializers.BooleanField(required=False);schedule_enabled=serializers.BooleanField(required=False);preparation_minutes=serializers.IntegerField(min_value=1,max_value=240,required=False)
    hours=HoursInput(many=True,required=False,max_length=7)
    def validate_hours(self,rows):
        if len({r['day'] for r in rows})!=len(rows):raise serializers.ValidationError('One opening window per day.')
        return rows

def app_data(row,operator=False):
    data={'id':row.pk,'campus':row.campus.slug,'name':row.name,'kind':row.kind,'state':row.state,'note':row.note,'merchant':row.merchant_id,'reviewed_at':row.reviewed_at}
    if operator:data['applicant']=row.applicant.username
    return data

def shop_data(row):
    return {'id':row.pk,'name':row.name,'campus':row.campus.slug,'kind':row.kind,'description':row.description,'version':row.version,'preparation_minutes':row.preparation_minutes,'accepting_orders':row.accepting_orders,'schedule_enabled':row.schedule_enabled,'open_now':is_accepting(row),'timezone':'Africa/Lagos','hours':list(row.hours.order_by('day').values('day','opens_at','closes_at'))}
class MyApplications(MerchantPrivate):
    def get(self,request):return Response({'results':[app_data(row) for row in MerchantApplication.objects.filter(applicant=request.user).select_related('campus').order_by('-pk')[:50]]})
    def post(self,request):
        s=ApplyInput(data=request.data);s.is_valid(raise_exception=True);row,created=apply(request.user,s.validated_data);return Response(app_data(row),status=201 if created else 200)
class CampusApplications(MerchantPrivate):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,'operations'):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied()
        return Response({'results':[app_data(row,True) for row in MerchantApplication.objects.filter(campus=campus,state='pending').select_related('campus','applicant').order_by('created_at','pk')[:100]]})
class ReviewInput(StrictInput):
    action=serializers.ChoiceField(choices=['approve','reject']);note=serializers.CharField(max_length=300,allow_blank=True,required=False)
class ApplicationReview(MerchantPrivate):
    def post(self,request,pk):
        initial=get_object_or_404(MerchantApplication,pk=pk)
        if not has_campus_role(request.user,initial.campus_id,'operations'):
            from django.http import Http404
            raise Http404()
        s=ReviewInput(data=request.data);s.is_valid(raise_exception=True);return Response(app_data(review(request.user,pk,s.validated_data['action'],s.validated_data.get('note',''))))
class ShopProfile(MerchantPrivate):
    def get(self,request,pk):return Response(shop_data(owned_merchant(request,pk)))
    def patch(self,request,pk):
        s=ShopInput(data=request.data);s.is_valid(raise_exception=True);return Response(shop_data(update_shop(request.user,pk,s.validated_data)))

def paid_orders(merchant):return Order.objects.filter(merchant=merchant,state='paid',payment__state='verified',payment__currency='NGN',payment__amount_kobo=F('total_kobo'))
def incoming_row(order):
    delivery=getattr(order,'delivery',None)
    return {'id':str(order.pk),'paid_at':order.paid_at,'total_kobo':order.total_kobo,'paused':order.paused,'lines':[{'name':line.name,'quantity':line.quantity,'unit_kobo':line.unit_kobo} for line in order.lines.all()],'delivery':{'id':delivery.pk,'state':delivery.state,'version':delivery.version,'point':delivery.point.name} if delivery else None}
class IncomingOrders(MerchantPrivate):
    def get(self,request,pk):
        merchant=owned_merchant(request,pk);rows=paid_orders(merchant).annotate(paused=Exists(Refund.objects.filter(order_id=OuterRef('pk'),state__in=['requested','simulated']))).select_related('delivery__point').prefetch_related('lines').order_by('paid_at','id')
        if request.query_params.get('history')!='1':rows=rows.exclude(delivery__state__in=['delivered','cancelled'])
        pager=Pages();page=pager.paginate_queryset(rows,request);return pager.get_paginated_response([incoming_row(row) for row in page])
class FulfilInput(StrictInput):
    action=serializers.ChoiceField(choices=['prepare','ready']);version=serializers.IntegerField(min_value=1)
class FulfilOrder(MerchantPrivate):
    def post(self,request,pk,order_id):
        merchant=owned_merchant(request,pk);order=get_object_or_404(paid_orders(merchant),pk=order_id)
        delivery=get_object_or_404(Delivery,order=order)
        s=FulfilInput(data=request.data);s.is_valid(raise_exception=True);d=transition(request.user,delivery.pk,s.validated_data['action'],s.validated_data['version'])
        return Response({'id':str(order.pk),'state':d.state,'version':d.version})
class ShopDashboard(MerchantPrivate):
    def get(self,request,pk):
        merchant=owned_merchant(request,pk);orders=paid_orders(merchant)
        sales=OrderLine.objects.filter(order__in=orders).aggregate(gross=Sum(F('quantity')*F('unit_kobo'),default=0),units=Sum('quantity',default=0))
        earned=Earning.objects.filter(order__merchant=merchant).aggregate(value=Sum('merchant_kobo',default=0))['value'];reversed_amount=Refund.objects.filter(order__merchant=merchant,state='simulated').aggregate(value=Sum('merchant_kobo',default=0))['value']
        return Response({'orders':orders.count(),'units':sales['units'],'gross_product_sales_kobo':sales['gross'],'simulated_refunds_kobo':Refund.objects.filter(order__merchant=merchant,state='simulated').aggregate(value=Sum('amount_kobo',default=0))['value'],'net_recognized_earnings_kobo':earned-reversed_amount,'reconciliation_warning':earned<reversed_amount,'environment':'simulation','note':'Recorded product sales before refunds; earnings are recognised after delivery. Not a bank balance or payout.'})
