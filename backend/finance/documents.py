from uuid import uuid4
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.db.models import Q,Sum
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus
from orders.models import Order,Payment,PaymentEvent
from orders.services import Conflict
from delivery.views import scoped
from .models import Settlement,Earning,DeliveryQuote
from .pdf import pdf_document,money,date

def owned_order(user,pk):
    return get_object_or_404(Order.objects.select_related("customer","merchant","campus","payment"),pk=pk,customer=user)

def verified(order):
    return order.state=="paid" and order.payment.state=="verified" and order.payment.amount_kobo==order.total_kobo and order.payment.currency=="NGN"

class OrderDocument(APIView):
    def get(self,request,pk,kind):
        order=owned_order(request.user,pk)
        if kind not in ("receipt","invoice","summary"):
            from django.http import Http404
            raise Http404
        if kind=="receipt" and not verified(order):
            raise Conflict("Receipt requires a verified payment.")
        if kind=="invoice" and order.state!="pending":
            raise Conflict("Invoice is available only for an unpaid pending order.")
        receipt=kind=="receipt"
        quote=DeliveryQuote.objects.filter(order=order).first()
        rows=[[l.name,l.quantity,money(l.unit_kobo),money(l.quantity*l.unit_kobo)] for l in order.lines.order_by("pk")]
        if quote:
            rows.append(["Nestly "+quote.mode.title()+" delivery",1,money(quote.fee_kobo),money(quote.fee_kobo)])
        reference=f"NST-{dict(receipt='RCP',invoice='INV',summary='ORD')[kind]}-{order.pk}"
        meta=[("Customer",order.customer.get_full_name() or order.customer.username),("Merchant",order.merchant.name),("Campus",order.campus.name),("Order reference",order.pk),("Order status",order.state.title()),("Created",date(order.created_at))]
        if receipt:
            meta.extend([("Verified at",date(order.payment.verified_at)),("Payment reference",order.payment.reference),("Payment method","Test payment adapter")])
            meta.append(("Payment attributed to",'Guest family payer (identity unverified; simulation)' if hasattr(order.payment,'guest_attribution') else order.payment.payer.username if order.payment.payer_id else order.customer.username))
        if quote:meta.append(("Collection point",quote.point.name))
        if kind=="invoice":meta.append(("Reservation expires",date(order.expires_at)))
        url=request.build_absolute_uri(reverse("verify-receipt",kwargs={"pk":order.pk})) if receipt else None
        return pdf_document({"receipt":"Payment receipt","invoice":"Order invoice","summary":"Order summary"}[kind],reference,meta,["Item","Qty","Unit price","Amount"],rows,("Total verified (test)" if receipt else "Order total",money(order.total_kobo)),note="TEST ENVIRONMENT - no real funds received. This is not proof of a bank transfer." if receipt else "Test environment. This document is not a payment receipt.",verification=url)

class VerifyReceipt(APIView):
    def get(self,request,pk):
        order=owned_order(request.user,pk)
        return Response({"reference":f"NST-RCP-{order.pk}","verified":verified(order),"environment":"test","amount_kobo":order.total_kobo})

class DeliveryDocument(APIView):
    def get(self,request,pk):
        d=get_object_or_404(scoped(request.user).select_related("order__campus","order__merchant","runner__user"),pk=pk)
        if d.state!="delivered":
            raise Conflict("Delivery confirmation requires customer receipt confirmation.")
        event=d.events.filter(action="confirm").order_by("-pk").first()
        return pdf_document("Delivery confirmation",f"NST-DLV-{d.pk}",[("Order",d.order_id),("Campus",d.order.campus.name),("Collection point",d.point.name),("Merchant",d.order.merchant.name),("Confirmed",date(event.created_at) if event else "Not recorded")],["Event","Time"],[["Customer confirmed receipt",date(event.created_at) if event else "Not recorded"]],note="Test environment. Confirms the delivery status, not a bank payment.")

def settlement_scope(user):
    campuses=RoleAssignment.objects.filter(user=user,role="operations",campus__active=True).values("campus_id")
    return Settlement.objects.filter(Q(beneficiary=user)|Q(campus_id__in=campuses)).select_related("campus","beneficiary")

class SettlementDocument(APIView):
    def get(self,request,pk):
        s=get_object_or_404(settlement_scope(request.user),pk=pk)
        rows=[[str(i.earning.order_id),i.kind.title(),money(i.amount_kobo)] for i in s.items.select_related("earning").order_by("pk")]
        return pdf_document("Weekly settlement statement",f"NST-STL-{s.pk}",[("Beneficiary",s.beneficiary.get_full_name() or s.beneficiary.username),("Campus",s.campus.name),("Week ending",s.period_end),("Status",s.get_state_display())],["Order reference","Allocation","Amount"],rows,("Settlement total",money(s.amount_kobo)),note="Simulation only. No bank transfer has occurred.")

class SettlementReport(APIView):
    def get(self,request):
        rows=settlement_scope(request.user).order_by("-period_end","pk")
        count=rows.count()
        if count>5000:
            raise Conflict("Report exceeds 5,000 records; use individual statements or raw CSV.")
        entries=[[f"NST-STL-{s.pk}",s.kind.title(),str(s.period_end),s.get_state_display(),money(s.amount_kobo)] for s in rows]
        return pdf_document("Settlement report",f"NST-STR-{uuid4()}",[("Prepared for",request.user.username),("Generated",date(timezone.now())),("Records",count)],["Reference","Type","Week ending","Status","Amount"],entries,note="Simulation only. Includes only records you are authorised to view.")

class EarningsReport(APIView):
    def get(self,request,slug):
        c=get_object_or_404(Campus,slug=slug,active=True)
        rows=Earning.objects.filter(order__campus=c)
        if has_campus_role(request.user,c.pk,"operations"):
            totals=rows.aggregate(gross=Sum("gross_kobo",default=0),merchant=Sum("merchant_kobo",default=0),runner=Sum("runner_kobo",default=0),platform=Sum("platform_kobo",default=0))
        else:
            totals={}
            if has_campus_role(request.user,c.pk,"merchant"):
                totals["merchant"]=rows.filter(order__merchant__owner=request.user).aggregate(amount=Sum("merchant_kobo",default=0))["amount"]
            if has_campus_role(request.user,c.pk,"runner"):
                totals["runner"]=rows.filter(runner__user=request.user).aggregate(amount=Sum("runner_kobo",default=0))["amount"]
            if not totals:raise PermissionDenied()
        return pdf_document("Earnings report",f"NST-ERN-{uuid4()}",[("Campus",c.name),("Prepared for",request.user.username),("Generated",date(timezone.now()))],["Allocation","Amount"],[[k.title(),money(v)] for k,v in totals.items()],note="Accrued test earnings, not a payout confirmation.")

class ReconciliationReport(APIView):
    def get(self,request,slug):
        c=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,c.pk,"operations"):raise PermissionDenied()
        from django.db.models import Count
        payments=Payment.objects.filter(order__campus=c)
        rows=[[r["state"].title(),r["count"],money(r["amount"])] for r in payments.values("state").annotate(count=Count("pk"),amount=Sum("amount_kobo")).order_by("state")]
        reviews=PaymentEvent.objects.filter(payment__order__campus=c).exclude(outcome="verified").count()
        return pdf_document("Payment reconciliation summary",f"NST-REC-{uuid4()}",[("Campus",c.name),("Generated",date(timezone.now())),("Events requiring review",reviews)],["Payment status","Records","Recorded amount"],rows,note="Test records. Pending and review amounts are not verified funds. Full bank reconciliation is not yet enabled.")
