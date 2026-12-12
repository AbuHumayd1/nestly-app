from functools import wraps
import hashlib,hmac
from django.conf import settings
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect,ensure_csrf_cookie
from django.views.decorators.http import require_GET
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView
from django.shortcuts import get_object_or_404
from .models import Order,GuestPaymentLink
from .guest_payments import create_link,revoke_link,owner_data,resolve_link,simulate_payment


def private(response):
    response['Cache-Control']='private, no-store'
    response['Referrer-Policy']='no-referrer'
    response['X-Robots-Tag']='noindex, nofollow, noarchive'
    return response

def private_view(view):
    @wraps(view)
    def wrapped(request,*args,**kwargs):return private(view(request,*args,**kwargs))
    return wrapped

@require_GET
@ensure_csrf_cookie
def guest_session(request):
    return private(JsonResponse({'csrf':get_token(request),'environment':'simulation'}))

class GuestThrottle(SimpleRateThrottle):
    scope='guest_payment';rate='60/min'
    def get_cache_key(self,request,view):
        # Do not trust caller-supplied forwarding headers or retain raw IPs.
        address=request.META.get('REMOTE_ADDR','unknown')
        key=hmac.new(settings.SECRET_KEY.encode(),address.encode(),hashlib.sha256).hexdigest()
        return 'guest-payment:'+key

class CapabilityInput(serializers.Serializer):
    token=serializers.RegexField(r'^[A-Za-z0-9_-]{43}$',max_length=43,min_length=43,trim_whitespace=False)
    def to_internal_value(self,data):
        if not isinstance(data,dict) or set(data)-set(self.fields):raise serializers.ValidationError({'non_field_errors':['Unexpected payment fields.']})
        return super().to_internal_value(data)

class PayInput(CapabilityInput):
    idempotency_key=serializers.UUIDField()
    consent=serializers.BooleanField()
    def validate_consent(self,value):
        if value is not True:raise serializers.ValidationError('Explicit consent is required.')
        return value

@method_decorator(csrf_protect,name='dispatch')
class GuestPublic(APIView):
    permission_classes=[AllowAny];authentication_classes=[]
    renderer_classes=[JSONRenderer];throttle_classes=[GuestThrottle]
    def finalize_response(self,request,response,*args,**kwargs):
        return private(super().finalize_response(request,response,*args,**kwargs))
    def post(self,request):
        if len(request.body)>4096:return Response({'detail':'Request too large.'},status=413)
        cls=PayInput if self.pay else CapabilityInput
        data=cls(data=request.data);data.is_valid(raise_exception=True)
        if self.pay:return Response(simulate_payment(data.validated_data['token'],data.validated_data['idempotency_key']))
        return Response(resolve_link(data.validated_data['token']))
    pay=False

class GuestPay(GuestPublic):pay=True

class OwnedPaymentLinks(APIView):
    renderer_classes=[JSONRenderer]
    def get(self,request,pk):
        order=get_object_or_404(Order,pk=pk,customer=request.user)
        return private(Response({'results':[owner_data(row) for row in GuestPaymentLink.objects.filter(order=order).select_related('order').order_by('-created_at')[:20]]}))
    def post(self,request,pk):
        if request.data:raise serializers.ValidationError('Payment amount and expiry are server-controlled.')
        link,token=create_link(request.user,pk)
        return private(Response({**owner_data(link),'token':token},status=201))

class RevokePaymentLink(APIView):
    renderer_classes=[JSONRenderer]
    def post(self,request,pk):return private(Response(owner_data(revoke_link(request.user,pk))))
