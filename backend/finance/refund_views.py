from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus
from marketplace.views import Pages
from .models import Refund, JournalTransfer
from .refunds import request_refund, review_refund
from .pdf import pdf_document, money, date
from .reconciliation import reconcile, consistent_snapshot
from django.db import transaction


def refund_scope(user):
    campuses=RoleAssignment.objects.filter(user=user,role="operations",campus__active=True).values("campus_id")
    return Refund.objects.filter(Q(order__customer=user)|Q(order__campus_id__in=campuses))


class RefundSerializer(serializers.ModelSerializer):
    can_review=serializers.SerializerMethodField()
    earned=serializers.SerializerMethodField()
    def get_can_review(self,obj):
        user=self.context.get("request").user if self.context.get("request") else None
        related=[obj.requested_by_id,obj.order.customer_id,obj.order.merchant.owner_id,obj.order.payment.payer_id]
        from delivery.models import Delivery
        d=Delivery.objects.filter(order=obj.order).select_related("runner").first()
        if d and d.runner_id:related.append(d.runner.user_id)
        return bool(user and user.pk not in related and has_campus_role(user,obj.order.campus_id,"operations"))
    def get_earned(self,obj):
        if not self.get_can_review(obj):return None
        from .models import Earning
        e=Earning.objects.filter(order=obj.order).first()
        return {k:getattr(e,k+"_kobo") for k in ("merchant","runner","platform")} if e else None
    def to_representation(self,instance):
        result=super().to_representation(instance)
        user=self.context.get("request").user if self.context.get("request") else None
        if not user or not has_campus_role(user,instance.order.campus_id,"operations"):
            for key in ("merchant_kobo","runner_kobo","platform_kobo","merchant_recovery","runner_recovery"):
                result.pop(key,None)
        return result
    class Meta:
        model=Refund
        fields=("id","order","key","amount_kobo","reason","state","requested_by","reviewed_by","policy_note","stock_decision","merchant_kobo","runner_kobo","platform_kobo","merchant_recovery","runner_recovery","can_review","earned")


class RequestInput(serializers.Serializer):
    order=serializers.UUIDField()
    key=serializers.UUIDField()
    reason=serializers.CharField(max_length=300)
    amount_kobo=serializers.IntegerField(min_value=1,required=False)


class Refunds(generics.ListAPIView):
    serializer_class=RefundSerializer
    pagination_class=Pages
    def get_queryset(self):
        return refund_scope(self.request.user).order_by("-created_at","pk")
    def post(self,request):
        s=RequestInput(data=request.data);s.is_valid(raise_exception=True)
        d=s.validated_data
        row=request_refund(request.user,d["order"],d["key"],d["reason"],d.get("amount_kobo"))
        return Response(RefundSerializer(row).data)


class ReviewInput(serializers.Serializer):
    action=serializers.ChoiceField(choices=["simulate","reject"])
    policy_note=serializers.CharField(max_length=300,required=False,default="")
    stock_decision=serializers.ChoiceField(choices=["retain","restock"],default="retain")
    allocations=serializers.DictField(child=serializers.IntegerField(min_value=0),required=False)


class RefundReview(APIView):
    def post(self,request,pk):
        get_object_or_404(refund_scope(request.user),pk=pk)
        s=ReviewInput(data=request.data);s.is_valid(raise_exception=True)
        return Response(RefundSerializer(review_refund(request.user,pk,**s.validated_data)).data)


class RefundDocument(APIView):
    def get(self,request,pk):
        r=get_object_or_404(refund_scope(request.user).select_related("order__campus"),pk=pk)
        from orders.services import Conflict
        if r.state!="simulated":raise Conflict("Receipt requires a completed simulation.")
        return pdf_document("Simulated refund receipt",f"NST-RFD-{r.pk}",[("Order",r.order_id),("Campus",r.order.campus.name),("Reviewed",date(r.reviewed_at)),("Policy",r.policy_note),("Stock disposition",r.stock_decision)],
            ["Description","Amount"],[[r.reason,money(r.amount_kobo)]],("Simulated refund",money(r.amount_kobo)),note="SIMULATION ONLY. No real funds returned. Original payment and earnings remain preserved. Allocated merchant/runner amounts are recorded as recoverable receivables.")


def operations_campus(user,slug):
    c=get_object_or_404(Campus,slug=slug,active=True)
    if not has_campus_role(user,c.pk,"operations"):raise PermissionDenied()
    return c


class Ledger(APIView):
    def get(self,request,slug):
        c=operations_campus(request.user,slug)
        result=reconcile(c)
        from .models import AutomationRun, ReconciliationReview
        result["scheduled_runs"]=list(AutomationRun.objects.filter(campus=c).order_by("-created_at").values("kind","key","state","result_count","attempts","last_error")[:20])
        result["reviews"]=list(ReconciliationReview.objects.filter(campus=c).order_by("-pk").values("reference","kind","note","actor_id")[:100])
        return Response(result)
    @transaction.atomic
    def post(self,request,slug):
        c=operations_campus(request.user,slug)
        class Input(serializers.Serializer):
            action=serializers.ChoiceField(choices=["dispatch","backfill","review"],default="dispatch")
            reference=serializers.CharField(max_length=160,required=False)
            kind=serializers.CharField(max_length=40,required=False)
            note=serializers.CharField(max_length=300,required=False)
        s=Input(data=request.data);s.is_valid(raise_exception=True)
        d=s.validated_data
        from .community import audit
        if d["action"]=="backfill":
            from .reconciliation import backfill
            result=backfill(c)
            audit(request.user,c.pk,c.pk,"ledger_missing_backfill")
            return Response(result)
        if d["action"]=="review":
            from rest_framework.exceptions import ValidationError
            if not all(d.get(k) for k in ("reference","kind","note")):raise ValidationError("Reference, discrepancy and review note are required.")
            result=reconcile(c)
            if {"reference":d["reference"],"kind":d["kind"]} not in result["discrepancies"]:raise ValidationError("Discrepancy no longer exists; refresh the ledger.")
            from .models import ReconciliationReview
            r=ReconciliationReview.objects.create(campus=c,actor=request.user,reference=d["reference"],kind=d["kind"],note=d["note"])
            return Response({"id":r.pk,"state":"reviewed","resolved":False})
        from .automation import automatic_saver
        return Response({"assigned":automatic_saver(request.user,c)})


class LedgerDocument(APIView):
    @consistent_snapshot
    def get(self,request,slug,kind):
        c=operations_campus(request.user,slug)
        from orders.services import Conflict
        if kind not in ("ledger","reconciliation"):raise Conflict("Unknown report.")
        result=reconcile(c)
        if kind=="ledger":
            rows=JournalTransfer.objects.filter(campus=c).order_by("pk")
            if rows.count()>5000:raise Conflict("Report exceeds 5,000 postings.")
            headers=["Reference","Debit","Credit","Amount"]
            entries=[[r.reference.replace(":",": "),r.debit,r.credit,money(r.amount_kobo)] for r in rows]
        else:
            headers=["Account (debit positive)","Balance"]
            entries=[[k,money(v)] for k,v in result["balances"].items()]
        return pdf_document(kind.title()+" report",f"NST-{kind.upper()}-{c.pk}",[("Campus",c.name),("Discrepancies",result["discrepancy_count"]),("Balanced",result["balanced"])],headers,entries,note="SIMULATION ONLY. Source-backed test ledger; no bank reconciliation or real transfer. Review discrepancies in the finance dashboard. Receivables require independent recovery; original settlements are unchanged.",compact=kind=="ledger")
