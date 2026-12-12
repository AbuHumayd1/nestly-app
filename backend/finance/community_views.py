from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.models import RoleAssignment
from campuses.models import Campus
from orders.services import Conflict
from .models import Sponsorship, RewardEntry, ReferralCode, Ambassador, Referral
from .community import invite_sponsor, sponsorship_action, attach_referral, ambassador_action
from .pdf import pdf_document, money


def shares(user):
    return Sponsorship.objects.filter(Q(sponsor=user)|Q(order__customer=user)).select_related("order__payment","order__customer","sponsor")


def share_data(row):
    return {"id":row.pk,"order":str(row.order_id),"customer":row.order.customer.username,
            "sponsor":row.sponsor.username,"state":row.state,"order_state":row.order.state,
            "amount_kobo":row.order.total_kobo,"payment_state":row.order.payment.state,
            "payment_reference":str(row.order.payment.reference) if row.state=="accepted" else None,
            "environment":"simulation"}


class InviteInput(serializers.Serializer):
    order=serializers.UUIDField()
    sponsor=serializers.CharField(max_length=150)


class Sponsorships(APIView):
    def get(self,request):
        return Response({"results":[share_data(r) for r in shares(request.user).order_by("-pk")[:100]]})
    def post(self,request):
        s=InviteInput(data=request.data);s.is_valid(raise_exception=True)
        return Response(share_data(invite_sponsor(request.user,s.validated_data["order"],s.validated_data["sponsor"])))


class SponsorshipAction(APIView):
    def get(self,request,pk):
        # A shared URL grants no access. Reuse precisely the existing actor scope.
        response=Response(share_data(get_object_or_404(shares(request.user),pk=pk)))
        response['Cache-Control']='private, no-store'
        return response
    def post(self,request,pk):
        get_object_or_404(shares(request.user),pk=pk)
        return Response(share_data(sponsorship_action(request.user,pk,request.data.get("action"))))


class SponsorStatement(APIView):
    def get(self,request):
        # Historical payment attribution remains visible to the payer after consent ends.
        rows=Sponsorship.objects.filter(sponsor=request.user,order__payment__payer=request.user,order__payment__state="verified").select_related("order__payment").order_by("pk")
        if rows.count()>5000:raise Conflict("Statement exceeds 5,000 records.")
        entries=[]
        for r in rows:
            refunded=r.order.refunds.filter(state="simulated").aggregate(n=Sum("amount_kobo",default=0))["n"]
            entries.append([str(r.order_id),money(r.order.total_kobo),money(refunded),money(r.order.total_kobo-refunded)])
        return pdf_document("Sponsor statement",f"NST-SPN-{request.user.pk}",[("Sponsor",request.user.get_full_name() or request.user.username)],
            ["Order","Verified test payment","Simulated refunds","Net test amount"],entries,note="SIMULATION ONLY. No real funds received or returned. Includes only verified payments attributed to you with sponsor consent.")


class Rewards(APIView):
    def get(self,request):
        code,_=ReferralCode.objects.get_or_create(user=request.user)
        rows=RewardEntry.objects.filter(beneficiary=request.user)
        return Response({"code":str(code.code),"points":rows.aggregate(n=Sum("points",default=0))["n"],
            "entries":list(rows.order_by("-pk").values("id","order_id","kind","points")[:100]),
            "pass":{"state":"groundwork","enrolment_enabled":False,"pricing":None,"eligibility":None},
            "note":"Non-cash test points only. Campus policy must be enabled. Signup alone earns nothing."})
    def post(self,request):
        class Input(serializers.Serializer):
            campus=serializers.SlugField()
            code=serializers.UUIDField()
        s=Input(data=request.data);s.is_valid(raise_exception=True)
        c=get_object_or_404(Campus,slug=s.validated_data["campus"],active=True)
        row=attach_referral(request.user,c,s.validated_data["code"])
        return Response({"id":row.pk,"state":"attributed","points_awarded":0})


class Ambassadors(APIView):
    def get(self,request):
        campuses=RoleAssignment.objects.filter(user=request.user,role="operations",campus__active=True).values("campus_id")
        rows=list(Ambassador.objects.filter(Q(user=request.user)|Q(campus_id__in=campuses)).select_related("user","campus").order_by("pk")[:100])
        from accounts.permissions import has_campus_role
        return Response({"results":[{"id":r.pk,"username":r.user.username,"campus":r.campus.slug,"state":r.state,"can_review":r.user_id!=request.user.pk and has_campus_role(request.user,r.campus_id,"operations"),
            "verified_referrals":Referral.objects.filter(referrer=r.user,campus=r.campus,qualifying_order__isnull=False).count(),
            "test_points":RewardEntry.objects.filter(beneficiary=r.user,order__campus=r.campus,kind__in=["referral","referral_reversal"]).aggregate(n=Sum("points",default=0))["n"]} for r in rows]})
    def post(self,request):
        class Input(serializers.Serializer):
            campus=serializers.SlugField()
            id=serializers.IntegerField(min_value=1,required=False)
            action=serializers.ChoiceField(choices=["apply","approve","suspend"])
        s=Input(data=request.data);s.is_valid(raise_exception=True)
        d=s.validated_data
        c=get_object_or_404(Campus,slug=d["campus"],active=True)
        row=ambassador_action(request.user,c,d.get("id"),d["action"])
        return Response({"id":row.pk,"state":row.state})


class RewardsReport(APIView):
    def get(self,request):
        rows=RewardEntry.objects.filter(beneficiary=request.user).order_by("pk")
        if rows.count()>5000:raise Conflict("Report exceeds 5,000 entries.")
        return pdf_document("Rewards activity",f"NST-RWD-{request.user.pk}",[("Account",request.user.username)],
            ["Order","Activity","Test points"],[[str(r.order_id),r.kind,r.points] for r in rows],note="SIMULATION ONLY. Non-cash points carry no monetary value or Nestly Pass entitlement. Refunded qualifying activity is reversed.")


class AmbassadorReport(APIView):
    def get(self,request):
        campuses=RoleAssignment.objects.filter(user=request.user,role="operations",campus__active=True).values("campus_id")
        rows=Ambassador.objects.filter(Q(user=request.user)|Q(campus_id__in=campuses)).select_related("user","campus").order_by("pk")
        if rows.count()>5000:raise Conflict("Report exceeds 5,000 ambassadors.")
        entries=[]
        for row in rows:
            count=Referral.objects.filter(referrer=row.user,campus=row.campus,qualifying_order__isnull=False).count()
            points=RewardEntry.objects.filter(beneficiary=row.user,order__campus=row.campus,kind__in=["referral","referral_reversal"]).aggregate(n=Sum("points",default=0))["n"]
            entries.append([row.user.username,row.campus.name,row.state,f"{count} / {points}"])
        return pdf_document("Ambassador activity report",f"NST-AMB-{request.user.pk}",[("Prepared for",request.user.username)],
            ["Ambassador","Campus","Status","Qualifying referrals / net test points"],entries,note="SIMULATION ONLY. Includes only your profile or campuses you operate. Approval grants no special reward rate, payout or Nestly Pass entitlement. Refunded activity reverses points; referral attribution history remains preserved.")
