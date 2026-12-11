from datetime import timedelta
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers,generics
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from accounts.permissions import has_campus_role
from campuses.models import Campus
from marketplace.views import Pages
from .models import Tariff,Earning,Settlement
from .services import generate_settlements,settlement_action

class Tariffs(APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True,internal_runner_allowed=True)
        if not has_campus_role(request.user,campus.pk,"customer"):
            raise PermissionDenied()
        return Response({"results":list(Tariff.objects.filter(campus=campus,enabled=True).order_by("fee_kobo").values("mode","fee_kobo"))})

class SettlementSerializer(serializers.ModelSerializer):
    class Meta:
        model=Settlement
        fields=("id","campus","beneficiary","kind","period_end","amount_kobo","state")
class Settlements(generics.ListAPIView):
    serializer_class=SettlementSerializer
    pagination_class=Pages
    def get_queryset(self):
        user=self.request.user
        from accounts.models import RoleAssignment
        operations=RoleAssignment.objects.filter(user=user,role="operations",campus__active=True).values("campus_id")
        return Settlement.objects.filter(Q(beneficiary=user)|Q(campus_id__in=operations)).order_by("-period_end","id")
class Generate(APIView):
    def post(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        today=timezone.localdate()
        period=today-timedelta(days=today.weekday()+1)
        rows=generate_settlements(request.user,campus,period)
        return Response(SettlementSerializer(rows,many=True).data)
class Action(APIView):
    def post(self,request,pk):
        s=settlement_action(request.user,pk,request.data.get("action"))
        return Response(SettlementSerializer(s).data)
class Earnings(APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        rows=Earning.objects.filter(order__campus=campus)
        from django.db.models import Sum
        if has_campus_role(request.user,campus.pk,"operations"):
            return Response(rows.aggregate(gross=Sum("gross_kobo",default=0),merchant=Sum("merchant_kobo",default=0),runner=Sum("runner_kobo",default=0),platform=Sum("platform_kobo",default=0)))
        return Response({"merchant":rows.filter(order__merchant__owner=request.user).aggregate(total=Sum("merchant_kobo",default=0))["total"],"runner":rows.filter(runner__user=request.user).aggregate(total=Sum("runner_kobo",default=0))["total"]})

class ExportSettlements(APIView):
    def get(self,request):
        import csv
        from django.http import StreamingHttpResponse
        from accounts.models import RoleAssignment
        operations=RoleAssignment.objects.filter(user=request.user,role="operations",campus__active=True).values("campus_id")
        rows=Settlement.objects.filter(Q(beneficiary=request.user)|Q(campus_id__in=operations)).order_by("-period_end","id").values_list("id","campus_id","beneficiary_id","kind","period_end","amount_kobo","state")
        class Echo:
            def write(self,value):return value
        writer=csv.writer(Echo())
        def stream():
            yield writer.writerow(["id","campus_id","beneficiary_id","kind","period_end","amount_kobo","state"])
            for row in rows.iterator(chunk_size=500):
                yield writer.writerow(row)
        response=StreamingHttpResponse(stream(),content_type="text/csv")
        response["Content-Disposition"]='attachment; filename="nestly-settlements.csv"'
        response["Cache-Control"]="private, no-store"
        return response
