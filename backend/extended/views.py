from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers,generics
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from accounts.models import RoleAssignment
from accounts.permissions import has_campus_role
from campuses.models import Campus
from marketplace.models import Merchant
from marketplace.views import Pages
from orders.views import LineInput,DeliveryInput,order_data
from finance.pdf import pdf_document,money,date
from .models import Bundle,Gift,SourcingRequest,Quote,ParcelPolicy
from . import services as s


def bundle_data(row):
    try:data=s.bundle_snapshot(row)
    except s.Conflict:
        data=dict(version=row.version,name=row.name,kind=row.kind,items=[],total_kobo=0,available=False)
    return {**data,'id':row.pk,'merchant':row.merchant_id,'description':row.description,'active':row.active,'campus':row.merchant.campus.slug}


class BundleInput(serializers.Serializer):
    merchant=serializers.IntegerField(min_value=1)
    name=serializers.CharField(max_length=160)
    kind=serializers.ChoiceField(choices=['packs','care'])
    description=serializers.CharField(max_length=500,allow_blank=True,default='')
    active=serializers.BooleanField(default=False)
    lines=LineInput(many=True,allow_empty=False,max_length=50)
    version=serializers.IntegerField(min_value=1,required=False)


class Bundles(APIView):
    permission_classes=[AllowAny]
    def get(self,request,slug):
        c=get_object_or_404(Campus,slug=slug,active=True)
        rows=Bundle.objects.filter(merchant__campus=c,merchant__active=True,merchant__approved=True,active=True).select_related('merchant__campus').order_by('pk')
        p=Pages();page=p.paginate_queryset(rows,request)
        return p.get_paginated_response([bundle_data(r) for r in page])


class ManageBundles(APIView):
    def get(self,request):
        campuses=RoleAssignment.objects.filter(user=request.user,role='merchant',campus__active=True).values('campus_id')
        rows=Bundle.objects.filter(merchant__owner=request.user,merchant__campus_id__in=campuses,merchant__active=True,merchant__approved=True).select_related('merchant__campus').order_by('pk')
        return Response({'results':[bundle_data(r) for r in rows[:100]]})
    def post(self,request,pk=None):
        data=BundleInput(data=request.data);data.is_valid(raise_exception=True)
        d=data.validated_data
        row=s.save_bundle(request.user,d['merchant'],d['name'],d['kind'],d['description'],d['active'],d['lines'],pk,d.get('version'))
        return Response(bundle_data(row))


class ReservationInput(serializers.Serializer):
    version=serializers.IntegerField(min_value=1)
    total_kobo=serializers.IntegerField(min_value=1)
    key=serializers.UUIDField()
    delivery=DeliveryInput(required=False)
    quantity=serializers.IntegerField(min_value=1,max_value=10,default=1)


class ReserveBundle(APIView):
    def post(self,request,pk):
        data=ReservationInput(data=request.data);data.is_valid(raise_exception=True)
        d=data.validated_data
        order,created=s.reserve_bundle(request.user,pk,d['version'],d['total_kobo'],d['key'],d.get('delivery'),d['quantity'])
        return Response(order_data(order),status=201 if created else 200)


def gifts(user):
    campuses=RoleAssignment.objects.filter(user=user,role='customer',campus__active=True).values('campus_id')
    return Gift.objects.filter(Q(sender=user)|Q(recipient=user),bundle__merchant__campus_id__in=campuses).select_related('sender','recipient','bundle__merchant__campus','order','point')


def gift_data(row,user):
    data={'id':row.pk,'sender':row.sender.username,'recipient':row.recipient.username,'state':row.state,'message':row.message,
          'name':row.snapshot['name'],'campus':row.bundle.merchant.campus.slug,'point':row.point_id,
          'can_accept':user.pk==row.recipient_id and not row.order_id and row.state=='invited','can_reserve':user.pk==row.sender_id and row.state=='accepted' and not row.order_id,
          'order':str(row.order_id) if row.order_id else None,'version':row.snapshot['version'],'total_kobo':row.snapshot['total_kobo']}
    if row.state=='accepted' or user.pk==row.sender_id:data['items']=row.snapshot['items']
    return data


class Gifts(APIView):
    def get(self,request):return Response({'results':[gift_data(r,request.user) for r in gifts(request.user).order_by('-pk')[:100]]})
    def post(self,request):
        class Input(ReservationInput):
            bundle=serializers.IntegerField(min_value=1)
            recipient=serializers.CharField(max_length=150)
            message=serializers.CharField(max_length=300,allow_blank=True,default='')
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        row=s.invite_gift(request.user,d['bundle'],d['version'],d['total_kobo'],d['key'],d['recipient'],d['message'])
        return Response(gift_data(row,request.user))


class GiftAction(APIView):
    def post(self,request,pk):
        get_object_or_404(gifts(request.user),pk=pk)
        class Input(serializers.Serializer):
            action=serializers.ChoiceField(choices=['accept','revoke','reserve'])
            point=serializers.IntegerField(min_value=1,required=False)
            key=serializers.UUIDField(required=False)
            delivery=DeliveryInput(required=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        if d['action']=='reserve':
            if not d.get('key'):raise serializers.ValidationError('Reservation key required.')
            order,created=s.reserve_gift(request.user,pk,d['key'],d.get('delivery'))
            return Response(order_data(order),status=201 if created else 200)
        return Response(gift_data(s.gift_action(request.user,pk,d['action'],d.get('point')),request.user))


def requests_for(user):
    roles=RoleAssignment.objects.filter(user=user,campus__active=True)
    return SourcingRequest.objects.filter(
        Q(customer=user,campus_id__in=roles.filter(role='customer').values('campus_id'))|
        Q(recipient=user,campus_id__in=roles.filter(role='customer').values('campus_id'))|
        Q(merchant__owner=user,campus_id__in=roles.filter(role='merchant').values('campus_id'))|
        Q(campus_id__in=roles.filter(role='operations').values('campus_id'))
    ).select_related('campus','merchant','recipient')


def quote_data(q):return {'id':q.pk,'revision':q.revision,'total_kobo':q.total_kobo,'items':q.items,'valid_until':q.valid_until}


def request_data(row,user):
    quotes=row.quotes.order_by('-revision')
    data={'id':row.pk,'campus':row.campus.slug,'kind':row.kind,'description':row.description,'version':row.version,'state':row.state,
          'consent':row.consent,'review_note':row.review_note,'policy':row.policy_snapshot,'merchant':row.merchant_id,
          'recipient':row.recipient.username if row.recipient_id else None,'order':str(row.order_id) if row.order_id else None,
          'can_consent':user.pk==row.recipient_id and row.consent=='pending',
          'can_withdraw':user.pk==row.recipient_id and row.consent=='accepted' and row.state not in ('cancelled','declined'),'can_accept':user.pk==row.customer_id and row.state=='quoted',
          'can_cancel':user.pk==row.customer_id and row.state not in ('ordered','cancelled','declined'),
          'can_review':has_campus_role(user,row.campus_id,'operations'),
          'can_quote':bool(row.merchant_id and row.merchant.owner_id==user.pk and has_campus_role(user,row.campus_id,'merchant')),
          'quotes':[quote_data(q) for q in quotes[:10]]}
    return data


class Requests(generics.ListAPIView):
    pagination_class=Pages
    def get(self,request):
        rows=requests_for(request.user).order_by('-pk')
        p=Pages();page=p.paginate_queryset(rows,request)
        return p.get_paginated_response([request_data(r,request.user) for r in page])
    def post(self,request):
        class Input(serializers.Serializer):
            campus=serializers.SlugField()
            key=serializers.UUIDField()
            kind=serializers.ChoiceField(choices=['request','parcel'])
            description=serializers.CharField(max_length=500)
            recipient=serializers.CharField(max_length=150,required=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        campus=get_object_or_404(Campus,slug=d['campus'],active=True)
        row=s.create_request(request.user,campus,d['key'],d['kind'],d['description'],d.get('recipient'))
        return Response(request_data(row,request.user))


class RequestAction(APIView):
    def post(self,request,pk):
        get_object_or_404(requests_for(request.user),pk=pk)
        class Input(serializers.Serializer):
            version=serializers.IntegerField(min_value=1)
            action=serializers.ChoiceField(choices=['cancel','consent','withdraw','assign','eligible','decline'])
            merchant=serializers.IntegerField(min_value=1,required=False)
            note=serializers.CharField(max_length=500,default='',allow_blank=True)
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        return Response(request_data(s.request_action(request.user,pk,d['version'],d['action'],d.get('merchant'),d['note']),request.user))


class OfferQuote(APIView):
    def post(self,request,pk):
        get_object_or_404(requests_for(request.user),pk=pk)
        class Input(serializers.Serializer):
            version=serializers.IntegerField(min_value=1)
            lines=LineInput(many=True,allow_empty=False,max_length=50)
            valid_until=serializers.DateTimeField()
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        return Response(quote_data(s.offer_quote(request.user,pk,d['version'],d['lines'],d['valid_until'])))


class AcceptQuote(APIView):
    def post(self,request,pk):
        get_object_or_404(requests_for(request.user),pk=pk)
        class Input(serializers.Serializer):
            version=serializers.IntegerField(min_value=1)
            quote=serializers.IntegerField(min_value=1)
            key=serializers.UUIDField()
            delivery=DeliveryInput(required=False)
        data=Input(data=request.data);data.is_valid(raise_exception=True);d=data.validated_data
        order,created=s.accept_quote(request.user,pk,d['quote'],d['version'],d['key'],d.get('delivery'))
        return Response(order_data(order),status=201 if created else 200)


class Policy(APIView):
    def get(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        row=ParcelPolicy.objects.filter(campus=campus).first()
        return Response({'enabled':bool(row and row.enabled and campus.internal_runner_allowed),'allowed_contents':row.allowed_contents if row else '',
                         'instructions':row.instructions if row else '', 'dispatch_enabled':False,
                         'can_manage':has_campus_role(request.user,campus.pk,'operations'),
                         'merchants':list(Merchant.objects.filter(campus=campus,approved=True,active=True).order_by('name').values('id','name')[:200])})
    @transaction.atomic
    def post(self,request,slug):
        campus=get_object_or_404(Campus,slug=slug,active=True)
        if not has_campus_role(request.user,campus.pk,'operations'):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied()
        class Input(serializers.Serializer):
            enabled=serializers.BooleanField()
            allowed_contents=serializers.CharField(max_length=1000)
            instructions=serializers.CharField(max_length=1000)
        data=Input(data=request.data);data.is_valid(raise_exception=True)
        ParcelPolicy.objects.update_or_create(campus=campus,defaults=data.validated_data)
        s.event(request.user,campus.pk,f'policy:{campus.pk}','parcel_policy_updated')
        return self.get(request,slug)


class RequestDocument(APIView):
    def get(self,request,pk):
        row=get_object_or_404(requests_for(request.user),pk=pk)
        quote=row.quotes.order_by('-revision').first()
        if quote:
            headers=['Item','Qty','Unit price','Amount']
            items=[[i['name'],i['quantity'],money(i['unit_kobo']),money(i['quantity']*i['unit_kobo'])] for i in quote.items]
        else:headers=['Request','Status'];items=[[row.description,row.state]]
        return pdf_document('Sourcing quote' if quote else 'Parcel enquiry' if row.kind=='parcel' else 'Sourcing request',f'NST-SVC-{row.pk}-V{row.version}',
            [('Campus',row.campus.name),('Status',row.state),('Recipient consent',row.consent),('Review decision',row.review_note or 'Not reviewed'),
             ('Quote valid until',date(quote.valid_until) if quote else 'No quote')],headers,items,
            ('Quoted goods total',money(quote.total_kobo)) if quote else None,
            note='TEST/SIMULATION ONLY. This is not a receipt, reserved stock, shipping approval or dispatch confirmation. A quote can expire or be superseded. Actual item availability and price are checked at reservation; any delivery tariff is displayed separately at checkout.')


class GiftDocument(APIView):
    def get(self,request,pk):
        row=get_object_or_404(gifts(request.user),pk=pk)
        # Never expose a sender payment reference or payer profile to the recipient.
        return pdf_document('Care package record',f'NST-GFT-{row.pk}',[('Package',row.snapshot['name']),('Sender',row.sender.username),('Recipient',row.recipient.username),('Consent',row.state)],
            ['Message','State'],[[row.message,row.state]],note='TEST/SIMULATION ONLY. Invitation/consent record, not a payment receipt or delivery confirmation. Payment documents remain with the purchaser/payer.')
