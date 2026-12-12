import hmac,hashlib,os
from django.db.models import Count, IntegerField, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce, Greatest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers,generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.renderers import JSONRenderer
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import PermissionDenied,ValidationError
from accounts.permissions import has_campus_role
from marketplace.views import Pages
from campuses.models import Campus
from .models import Order,OrderLine,Payment,PaymentEvent
from .services import cancel,record_verified_event,checkout_for_campus

class LineInput(serializers.Serializer):
    product=serializers.IntegerField(min_value=1)
    quantity=serializers.IntegerField(min_value=1,max_value=100)

class DeliveryInput(serializers.Serializer):
    mode=serializers.ChoiceField(choices=['saver','express','scheduled'])
    point=serializers.IntegerField(min_value=1)
    expected_fee_kobo=serializers.IntegerField(min_value=0,max_value=1000000000)
    scheduled_for=serializers.DateTimeField(required=False)

class CheckoutInput(serializers.Serializer):
    delivery=DeliveryInput(required=False)
    campus=serializers.SlugField(max_length=100)
    idempotency_key=serializers.UUIDField()
    lines=LineInput(many=True,allow_empty=False,max_length=50)

def order_data(order):
    lines=getattr(order,"response_lines",None)
    if lines is None:
        lines=list(order.lines.values("product_id","name","quantity","unit_kobo"))
    return {"id":str(order.pk),"state":order.state,"total_kobo":order.total_kobo,
        "expires_at":order.expires_at,"payment_reference":str(order.payment.reference),
        "payment_state":order.payment.state,"payment_mode":"test" if os.getenv("NESTLY_TEST_PAYMENT_SECRET") or (order.payment.state=="verified" and hasattr(order.payment,"guest_attribution")) else "disabled",
        "lines":lines}

class OrderSerializer(serializers.ModelSerializer):
    merchant_name=serializers.CharField(source="merchant.name",read_only=True)
    item_name=serializers.CharField(read_only=True,allow_null=True)
    other_items=serializers.IntegerField(read_only=True)

    class Meta:
        model=Order
        fields=("id","state","total_kobo","created_at","expires_at","merchant","campus","merchant_name","item_name","other_items")

class Orders(generics.ListAPIView):
    renderer_classes=[JSONRenderer]
    serializer_class=OrderSerializer
    pagination_class=Pages
    def get_queryset(self):
        line=OrderLine.objects.filter(order_id=OuterRef("pk"))
        # A fixed query shape: names come from this customer's order snapshots, not catalogue lookup.
        line_count=line.order_by().values("order_id").annotate(count=Count("pk")).values("count")
        return (Order.objects.filter(customer=self.request.user).select_related("merchant")
            .annotate(item_name=Subquery(line.order_by("pk").values("name")[:1]),
                other_items=Greatest(Value(0),Coalesce(Subquery(line_count,output_field=IntegerField()),Value(0))-Value(1)))
            .order_by("-created_at","id"))
    def post(self,request):
        s=CheckoutInput(data=request.data)
        s.is_valid(raise_exception=True)
        d=s.validated_data
        order,created=checkout_for_campus(request.user,d["campus"],d["lines"],d["idempotency_key"],d.get("delivery"))
        return Response(order_data(order),status=201 if created else 200)

class OrderDetail(APIView):
    renderer_classes=[JSONRenderer]
    def get(self,request,pk):
        order=get_object_or_404(Order.objects.select_related("payment","delivery_quote"),pk=pk,customer=request.user)
        data=order_data(order)
        if hasattr(order,"delivery_quote"):
            data["delivery_fee_kobo"]=order.delivery_quote.fee_kobo
        return Response(data)
    def post(self,request,pk):
        return Response(order_data(cancel(pk,request.user)))

class EventInput(serializers.Serializer):
    reference=serializers.UUIDField()
    event_id=serializers.CharField(max_length=128)
    amount_kobo=serializers.IntegerField(min_value=1,max_value=5000000000000)
    currency=serializers.CharField(min_length=3,max_length=3)

class TestPaymentWebhook(APIView):
    permission_classes=[AllowAny]
    authentication_classes=[]
    def post(self,request):
        secret=os.getenv("NESTLY_TEST_PAYMENT_SECRET")
        if not secret:
            return Response({"detail":"Test payments disabled"},status=404)
        body=request.body
        if len(body)>16384:
            return Response({"detail":"Payload too large"},status=413)
        expected=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,request.headers.get("X-Nestly-Signature","")):
            raise PermissionDenied("Invalid signature")
        s=EventInput(data=request.data)
        s.is_valid(raise_exception=True)
        d=s.validated_data
        get_object_or_404(Payment,reference=d["reference"])
        event=record_verified_event(d["reference"],d["event_id"],d["amount_kobo"],d["currency"])
        return Response({"outcome":event.outcome})

class Reconciliation(APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,"operations"):
            raise PermissionDenied()
        from django.db.models import Sum,Count
        payments=Payment.objects.filter(order__campus=campus)
        summary=list(payments.values("state").annotate(count=Count("pk"),amount_kobo=Sum("amount_kobo")).order_by("state"))
        events=PaymentEvent.objects.filter(payment__order__campus=campus).exclude(outcome="verified").order_by("-created_at","id")
        return Response({"summary":summary,"review_count":events.count(),"review_events":list(events.values("event_id","payment__reference","amount_kobo","currency","outcome","created_at")[:100])})
