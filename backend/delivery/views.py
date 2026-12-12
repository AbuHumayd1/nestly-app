from django.db import transaction
from django.db.models import Q,Exists,OuterRef
from django.shortcuts import get_object_or_404
from rest_framework import serializers,generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus,CollectionPoint
from marketplace.views import Pages
from .models import Runner,Delivery
from .services import request_delivery,transition,BUSY,assign_batch

class PrivateDeliveryResponse:
    def finalize_response(self,request,response,*args,**kwargs):
        response=super().finalize_response(request,response,*args,**kwargs)
        response['Cache-Control']='private, no-store'
        return response

class RunnerSerializer(serializers.ModelSerializer):
    username=serializers.CharField(source="user.username",read_only=True)
    class Meta:
        model=Runner
        fields=("id","username","campus","verified","available")

class DeliverySerializer(serializers.ModelSerializer):
    incident_open=serializers.BooleanField(read_only=True,default=False)
    point_name=serializers.CharField(source="point.name")
    mode=serializers.CharField(source="order.delivery_quote.mode",default="legacy",read_only=True)
    class Meta:
        model=Delivery
        fields=("id","order","point","point_name","runner","batch","mode","state","version","updated_at","incident_open")

def scoped(user):
    from experience.models import SupportCase
    roles=RoleAssignment.objects.filter(user=user,campus__active=True)
    return Delivery.objects.filter(
        Q(order__customer=user,order__campus_id__in=roles.filter(role="customer").values("campus_id"))|
        Q(order__gift__recipient=user,order__gift__state='accepted',order__campus_id__in=roles.filter(role="customer").values("campus_id"))|
        Q(order__merchant__owner=user,order__campus_id__in=roles.filter(role="merchant").values("campus_id"))|
        Q(runner__user=user,order__campus_id__in=roles.filter(role="runner").values("campus_id"))|
        Q(order__campus_id__in=roles.filter(role="operations").values("campus_id"))
    ).annotate(incident_open=Exists(SupportCase.objects.filter(order_id=OuterRef('order_id'),kind='incident',state='open'))).select_related("point","order__delivery_quote").order_by("-updated_at","id")

class DeliveryInput(serializers.Serializer):
    order=serializers.UUIDField()
    point=serializers.IntegerField(min_value=1)
class ActionInput(serializers.Serializer):
    action=serializers.CharField(max_length=24)
    version=serializers.IntegerField(min_value=1)
    runner=serializers.IntegerField(min_value=1,required=False)
    note=serializers.CharField(max_length=300,required=False,allow_blank=True)
class Deliveries(PrivateDeliveryResponse,generics.ListAPIView):
    serializer_class=DeliverySerializer
    pagination_class=Pages
    def get_queryset(self):
        rows=scoped(self.request.user)
        campus=self.request.query_params.get('campus','')
        if campus:
            campus=serializers.SlugField(max_length=100).run_validation(campus)
            rows=rows.filter(order__campus__slug=campus)
        return rows
    def post(self,request):
        s=DeliveryInput(data=request.data);s.is_valid(raise_exception=True)
        d,created=request_delivery(request.user,s.validated_data["order"],s.validated_data["point"])
        return Response(DeliverySerializer(d).data,status=201 if created else 200)
class DeliveryDetail(PrivateDeliveryResponse,APIView):
    def get(self,request,pk):
        d=get_object_or_404(scoped(request.user),pk=pk)
        data=DeliverySerializer(d).data
        data['merchant_name']=d.order.merchant.name
        data['items']=list(d.order.lines.values('name','quantity'))
        data["history"]=list(d.events.order_by("id").values("action","state","created_at","note"))
        return Response(data)
    def post(self,request,pk):
        get_object_or_404(scoped(request.user),pk=pk)
        s=ActionInput(data=request.data);s.is_valid(raise_exception=True)
        a=s.validated_data
        d=transition(request.user,pk,a["action"],a["version"],a.get("runner"),a.get("note",""))
        return Response(DeliverySerializer(d).data)
class Points(PrivateDeliveryResponse,APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,"customer"):
            raise PermissionDenied()
        return Response({"enabled":campus.internal_runner_allowed,"results":list(CollectionPoint.objects.filter(campus=campus,active=True).order_by("name").values("id","name")[:200])})
class AvailabilityInput(serializers.Serializer):
    available=serializers.BooleanField()
class MyRunner(PrivateDeliveryResponse,APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,"runner"):
            raise PermissionDenied()
        r=Runner.objects.filter(user=request.user,campus=campus).first()
        return Response(RunnerSerializer(r).data if r else None)
    @transaction.atomic
    def post(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,"runner"):
            raise PermissionDenied()
        s=AvailabilityInput(data=request.data);s.is_valid(raise_exception=True)
        r,_=Runner.objects.get_or_create(user=request.user,campus=campus)
        r=Runner.objects.select_for_update().get(pk=r.pk)
        available=s.validated_data["available"]
        if available and (not r.verified or not campus.internal_runner_allowed):
            raise PermissionDenied("Runner verification and campus approval required.")
        if not available and Delivery.objects.filter(runner=r,state__in=BUSY).exists():
            from orders.services import Conflict
            raise Conflict("Finish active assignment first.")
        r.available=available;r.save(update_fields=["available"])
        return Response(RunnerSerializer(r).data)
class Runners(PrivateDeliveryResponse,generics.ListAPIView):
    serializer_class=RunnerSerializer
    pagination_class=Pages
    def get_queryset(self):
        campus=get_object_or_404(Campus,slug=self.kwargs["slug"],active=True)
        if not has_campus_role(self.request.user,campus.pk,"operations"):
            raise PermissionDenied()
        return Runner.objects.filter(campus=campus).select_related("user").order_by("id")
class VerifyInput(serializers.Serializer):
    verified=serializers.BooleanField()
class VerifyRunner(PrivateDeliveryResponse,APIView):
    @transaction.atomic
    def post(self,request,pk):
        r=get_object_or_404(Runner.objects.select_for_update(),pk=pk)
        if not has_campus_role(request.user,r.campus_id,"operations") or r.user_id==request.user.pk:
            raise PermissionDenied()
        s=VerifyInput(data=request.data);s.is_valid(raise_exception=True)
        r.verified=s.validated_data["verified"]
        if not r.verified:r.available=False
        r.save(update_fields=["verified","available"])
        from experience.services import log
        log(r.campus_id,request.user,'runner.verify',f'runner:{r.pk}',{'verified':r.verified})
        return Response(RunnerSerializer(r).data)

class BatchItem(serializers.Serializer):
    id=serializers.IntegerField(min_value=1)
    version=serializers.IntegerField(min_value=1)
class BatchInput(serializers.Serializer):
    runner=serializers.IntegerField(min_value=1)
    deliveries=BatchItem(many=True,min_length=2,max_length=4)
class Batches(PrivateDeliveryResponse,APIView):
    def post(self,request):
        s=BatchInput(data=request.data);s.is_valid(raise_exception=True)
        data=s.validated_data
        versions={d["id"]:d["version"] for d in data["deliveries"]}
        if len(versions)!=len(data["deliveries"]):
            from rest_framework.exceptions import ValidationError
            raise ValidationError("Duplicate delivery.")
        batch=assign_batch(request.user,versions,data["runner"])
        return Response({"id":batch.pk,"active":batch.active},status=201)
