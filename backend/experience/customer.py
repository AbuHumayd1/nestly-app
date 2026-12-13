from django.db import transaction
from django.db.models import Q,Avg,Count
from django.core.files.storage import default_storage
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from orders.models import Order
from orders.services import Conflict
from delivery.models import DeliveryEvent
from marketplace.models import Product
from marketplace.trading import is_accepting
from .models import Notice,Feedback
from .notifications import dispatch
from .views import PrivateView,StrictInput,Pages

def inbox_for(user):
    memberships=RoleAssignment.objects.filter(user=user,campus__active=True).values('campus_id')
    return Notice.objects.filter(recipient=user,campus_id__in=memberships).order_by('-created_at','-pk')
class Inbox(PrivateView):
    def get(self,request):
        dispatch(request.user.pk);rows=inbox_for(request.user);pager=Pages();result=pager.get_paginated_response(list(pager.paginate_queryset(rows.values('id','title','body','href','created_at','read_at'),request)));result.data['unread']=rows.filter(read_at=None).count();return result
    @transaction.atomic
    def post(self,request):
        if request.data!={'action':'read_all'}:raise serializers.ValidationError('Unknown inbox action.')
        ids=list(inbox_for(request.user).filter(read_at=None).values_list('pk',flat=True)[:100]);changed=Notice.objects.filter(pk__in=ids,read_at=None).update(read_at=timezone.now());return Response({'read':changed})
class Acknowledge(PrivateView):
    @transaction.atomic
    def post(self,request,pk):
        row=get_object_or_404(inbox_for(request.user).select_for_update(),pk=pk)
        if row.read_at is None:row.read_at=timezone.now();row.save(update_fields=['read_at'])
        return Response({'id':row.pk,'read_at':row.read_at})

def may_feedback(user,order):
    return order.state=='paid' and order.payment.state=='verified' and order.payment.amount_kobo==order.total_kobo and order.payment.currency=='NGN' and DeliveryEvent.objects.filter(delivery__order=order,delivery__state='delivered',action='confirm',actor=user).exists()
class RepeatPreview(PrivateView):
    def get(self,request,pk):
        order=get_object_or_404(Order.objects.select_related('campus','merchant','payment'),pk=pk,customer=request.user)
        if not has_campus_role(request.user,order.campus_id,'customer'):raise PermissionDenied()
        if order.state not in ['paid','cancelled','expired']:raise Conflict('Finish or cancel this reservation before repeating it.')
        rows=list(order.lines.order_by('pk'));products={p.pk:p for p in Product.objects.filter(pk__in=[r.product_id for r in rows],merchant=order.merchant).select_related('merchant__campus')};items=[];unavailable=[]
        shop=order.merchant;open_now=shop.active and shop.approved and is_accepting(shop)
        for row in rows:
            product=products.get(row.product_id)
            if not product or not product.active or product.stock<row.quantity or not open_now:unavailable.append({'name':row.name,'quantity':row.quantity,'reason':'Currently unavailable'});continue
            items.append({'quantity':row.quantity,'product':{'id':product.pk,'name':product.name,'description':product.description,'category':product.category,'price_kobo':product.price_kobo,'merchant':shop.pk,'merchant_name':shop.name,'featured':shop.featured,'image':default_storage.url(product.image.name) if product.image else None,'available':True}})
        return Response({'campus':{'id':order.campus_id,'name':order.campus.name,'slug':order.campus.slug},'items':items,'unavailable':unavailable,'can_feedback':may_feedback(request.user,order) and not Feedback.objects.filter(order=order).exists(),'note':'Current prices and availability. Review your cart and choose delivery and family permissions again.'})
class FeedbackInput(StrictInput):
    order=serializers.UUIDField();rating=serializers.IntegerField(min_value=1,max_value=5);body=serializers.CharField(max_length=500,allow_blank=True,required=False)
class FeedbackFilter(StrictInput):
    campus=serializers.SlugField(max_length=100,required=False)
    rating=serializers.IntegerField(min_value=1,max_value=5,required=False)
    page=serializers.IntegerField(min_value=1,required=False)
class Feedbacks(PrivateView):
    def get(self,request):
        managed=RoleAssignment.objects.filter(user=request.user,role='operations',campus__active=True).values('campus_id');memberships=RoleAssignment.objects.filter(user=request.user,campus__active=True).values('campus_id')
        filters=FeedbackFilter(data=request.query_params.dict());filters.is_valid(raise_exception=True);data=filters.validated_data
        rows=Feedback.objects.filter(Q(author=request.user,order__campus_id__in=memberships)|Q(order__campus_id__in=managed)).order_by('-pk')
        if 'campus' in data:rows=rows.filter(order__campus__slug=data['campus'])
        if 'rating' in data:rows=rows.filter(rating=data['rating'])
        summary=rows.aggregate(count=Count('pk'),average_rating=Avg('rating'))
        pager=Pages();result=pager.get_paginated_response(list(pager.paginate_queryset(rows.values('id','order_id','rating','body','created_at'),request)));result.data['summary']=summary;return result
    @transaction.atomic
    def post(self,request):
        s=FeedbackInput(data=request.data);s.is_valid(raise_exception=True);data=s.validated_data;order=get_object_or_404(Order.objects.select_for_update(of=('self',)).select_related('payment'),pk=data['order'])
        if not has_campus_role(request.user,order.campus_id,'customer') or not may_feedback(request.user,order):raise PermissionDenied('Feedback requires your verified delivery confirmation.')
        old=Feedback.objects.filter(order=order).first();body=data.get('body','')
        if old:
            if (old.author_id,old.rating,old.body)!=(request.user.pk,data['rating'],body):raise Conflict('Feedback is already recorded.')
            return Response({'id':old.pk,'recorded':True})
        row=Feedback.objects.create(order=order,author=request.user,rating=data['rating'],body=body);return Response({'id':row.pk,'recorded':True},status=201)
