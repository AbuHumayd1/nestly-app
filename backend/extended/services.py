from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied,ValidationError
from accounts.permissions import has_campus_role
from campuses.models import CollectionPoint
from marketplace.models import Product,Merchant
from orders.services import checkout,Conflict
from .models import Bundle,BundleItem,BundleReservation,Gift,ParcelPolicy,SourcingRequest,Quote,ServiceEvent


def event(actor,campus,subject,action):
    ServiceEvent.objects.create(actor=actor,campus_id=campus,subject=str(subject),action=action)


def customer_lock(user,campus):
    get_user_model().objects.select_for_update().get(pk=user.pk)
    if not has_campus_role(user,campus,'customer'):raise PermissionDenied()


def items_snapshot(merchant,lines):
    quantities={r['product']:r['quantity'] for r in lines}
    if not lines or len(lines)>50 or len(lines)!=len(quantities) or any(not 1<=n<=100 for n in quantities.values()):
        raise ValidationError('Choose unique products with quantities between one and 100.')
    products=list(Product.objects.filter(pk__in=quantities,merchant=merchant,active=True).order_by('pk'))
    if not merchant.approved or not merchant.active or len(products)!=len(lines):raise Conflict('Approved active catalogue products are required.')
    return [dict(product=p.pk,name=p.name,quantity=quantities[p.pk],unit_kobo=p.price_kobo,available=p.stock>=quantities[p.pk]) for p in products]


def bundle_snapshot(bundle):
    items=items_snapshot(bundle.merchant,list(bundle.items.values('product','quantity')))
    return dict(bundle=bundle.pk,version=bundle.version,name=bundle.name,kind=bundle.kind,items=items,total_kobo=sum(i['quantity']*i['unit_kobo'] for i in items),available=all(i['available'] for i in items))


@transaction.atomic
def save_bundle(actor,merchant_id,name,kind,description,active,lines,pk=None,version=None):
    merchant=get_object_or_404(Merchant,pk=merchant_id,owner=actor,approved=True,active=True,campus__active=True)
    if not has_campus_role(actor,merchant.campus_id,'merchant'):raise PermissionDenied()
    items_snapshot(merchant,lines)
    if pk:
        row=get_object_or_404(Bundle.objects.select_for_update(),pk=pk,merchant=merchant)
        if row.version!=version:raise Conflict('Refresh the bundle before changing it.')
        row.version+=1
    else:row=Bundle(merchant=merchant)
    row.name=name;row.kind=kind;row.description=description;row.active=active;row.save()
    row.items.all().delete()
    BundleItem.objects.bulk_create([BundleItem(bundle=row,product_id=i['product'],quantity=i['quantity']) for i in lines])
    event(actor,merchant.campus_id,f'bundle:{row.pk}','bundle_saved')
    return row


def current_bundle(pk,version,total):
    row=get_object_or_404(Bundle.objects.select_for_update(of=('self',)).select_related('merchant__campus'),pk=pk,active=True,merchant__approved=True,merchant__active=True,merchant__campus__active=True)
    snap=bundle_snapshot(row)
    if snap['version']!=version or snap['total_kobo']!=total:raise Conflict('Bundle changed; refresh its contents and price.')
    return row,snap


def reserve_snapshot(actor,campus,snapshot,key,delivery,source):
    if not delivery:raise Conflict('Choose an enabled campus delivery option before reserving this service order.')
    items=snapshot['items']
    return checkout(actor,campus,[dict(product=i['product'],quantity=i['quantity']) for i in items],key,delivery,
                    source=source,expected_prices={i['product']:i['unit_kobo'] for i in items})


@transaction.atomic
def reserve_bundle(actor,pk,version,total,key,delivery=None,quantity=1):
    bundle=get_object_or_404(Bundle,pk=pk)
    customer_lock(actor,bundle.merchant.campus_id)
    import hashlib,json
    identity=hashlib.sha256(json.dumps([pk,version,total,delivery,quantity],sort_keys=True,default=str).encode()).hexdigest()
    from orders.models import Order
    old=Order.objects.filter(customer=actor,idempotency_key=key).first()
    if old:
        binding=BundleReservation.objects.filter(order=old,bundle=bundle,fingerprint=identity).first()
        if not binding:raise Conflict('Reservation key belongs to another checkout.')
        return old,False
    if not 1<=quantity<=10 or total%quantity:raise ValidationError('Choose one to ten packs and the displayed total.')
    row,snapshot=current_bundle(pk,version,total//quantity)
    for item in snapshot['items']:
        item['quantity']*=quantity
        if item['quantity']>100:raise ValidationError('This selection exceeds the per-item reservation limit.')
    snapshot['total_kobo']=total
    order,created=reserve_snapshot(actor,row.merchant.campus,snapshot,key,delivery,f'bundle:{pk}:{version}:{quantity}')
    BundleReservation.objects.create(order=order,bundle=row,fingerprint=identity,snapshot=snapshot)
    if created:event(actor,row.merchant.campus_id,f'order:{order.pk}','bundle_reserved')
    return order,created


@transaction.atomic
def invite_gift(actor,pk,version,total,key,recipient,message):
    row=get_object_or_404(Bundle,pk=pk)
    customer_lock(actor,row.merchant.campus_id)
    existing=Gift.objects.filter(sender=actor,key=key).first()
    if existing:
        if existing.bundle_id!=pk or existing.recipient.username!=recipient or existing.message!=message or existing.snapshot['version']!=version or existing.snapshot['total_kobo']!=total:
            raise Conflict('Gift key already belongs to another invitation.')
        return existing
    row,snapshot=current_bundle(pk,version,total)
    target=get_object_or_404(get_user_model(),username=recipient,is_active=True)
    if target.pk==actor.pk or not has_campus_role(target,row.merchant.campus_id,'customer'):raise ValidationError('Choose another active campus customer.')
    gift=Gift.objects.create(bundle=row,sender=actor,recipient=target,key=key,snapshot=snapshot,message=message)
    event(actor,row.merchant.campus_id,f'gift:{gift.pk}','recipient_invited')
    return gift


@transaction.atomic
def gift_action(actor,pk,action,point=None):
    row=get_object_or_404(Gift.objects.select_for_update(of=('self',)).select_related('bundle__merchant'),pk=pk)
    campus=row.bundle.merchant.campus_id
    if actor.pk not in (row.sender_id,row.recipient_id) or not has_campus_role(actor,campus,'customer'):raise PermissionDenied()
    if row.order_id:raise Conflict('Gift is already reserved; use order cancellation/refund and delivery issue workflows.')
    if action=='accept' and actor.pk==row.recipient_id:
        if row.state not in ('invited','accepted'):raise Conflict('Invitation was withdrawn.')
        row.point=get_object_or_404(CollectionPoint,pk=point,campus_id=campus,active=True)
        row.state='accepted'
    elif action=='revoke':row.state='revoked'
    else:raise PermissionDenied()
    row.save(update_fields=['point','state'])
    event(actor,campus,f'gift:{row.pk}','recipient_'+action)
    return row


@transaction.atomic
def reserve_gift(actor,pk,key,delivery):
    row=get_object_or_404(Gift.objects.select_for_update(of=('self',)).select_related('bundle__merchant__campus'),pk=pk,sender=actor)
    customer_lock(actor,row.bundle.merchant.campus_id)
    if row.order_id:
        if row.order.idempotency_key!=key:raise Conflict('Gift already has a reserved order.')
        return reserve_snapshot(actor,row.bundle.merchant.campus,row.snapshot,key,delivery,f'gift:{row.pk}')
    if row.state!='accepted' or not has_campus_role(row.recipient,row.bundle.merchant.campus_id,'customer'):raise Conflict('Active recipient consent is required.')
    if not delivery or delivery['point']!=row.point_id:raise Conflict('Use the collection point accepted by the recipient and an enabled delivery tariff.')
    bundle,snapshot=current_bundle(row.bundle_id,row.snapshot['version'],row.snapshot['total_kobo'])
    # A price-neutral change to individual item prices also requires fresh consent.
    if [(i['product'],i['quantity'],i['unit_kobo']) for i in snapshot['items']]!=[(i['product'],i['quantity'],i['unit_kobo']) for i in row.snapshot['items']]:raise Conflict('Gift contents changed; obtain fresh consent.')
    order,created=reserve_snapshot(actor,bundle.merchant.campus,row.snapshot,key,delivery,f'gift:{row.pk}')
    row.order=order;row.save(update_fields=['order'])
    event(actor,bundle.merchant.campus_id,f'gift:{row.pk}','gift_reserved')
    return order,created


@transaction.atomic
def create_request(actor,campus,key,kind,description,recipient=None):
    customer_lock(actor,campus.pk)
    old=SourcingRequest.objects.filter(customer=actor,key=key).first()
    if old:
        if (old.campus_id,old.kind,old.description,old.recipient.username if old.recipient_id else None)!=(campus.pk,kind,description,recipient):raise Conflict('Request key already used.')
        return old
    target=None;consent='not_required';policy={}
    if kind=='parcel':
        configured=get_object_or_404(ParcelPolicy,campus=campus,enabled=True)
        if not configured.allowed_contents.strip() or not campus.internal_runner_allowed:raise Conflict('Permitted parcel intake is not configured.')
        target=get_object_or_404(get_user_model(),username=recipient,is_active=True)
        if target.pk==actor.pk or not has_campus_role(target,campus.pk,'customer'):raise ValidationError('Choose another active campus recipient.')
        consent='pending';policy=dict(allowed_contents=configured.allowed_contents,instructions=configured.instructions)
    elif kind!='request':raise ValidationError('Unknown service.')
    row=SourcingRequest.objects.create(customer=actor,campus=campus,key=key,kind=kind,description=description,recipient=target,consent=consent,policy_snapshot=policy)
    event(actor,campus.pk,f'request:{row.pk}','request_created')
    return row


@transaction.atomic
def request_action(actor,pk,version,action,merchant=None,note=''):
    row=get_object_or_404(SourcingRequest.objects.select_for_update(),pk=pk)
    if row.version!=version:raise Conflict('Refresh the request before updating.')
    operations=has_campus_role(actor,row.campus_id,'operations')
    customer=actor.pk==row.customer_id and has_campus_role(actor,row.campus_id,'customer')
    recipient=actor.pk==row.recipient_id and has_campus_role(actor,row.campus_id,'customer')
    if not (operations or customer or recipient):raise PermissionDenied()
    if row.state in ('ordered','cancelled','declined'):raise Conflict('Request is closed; use the linked order/refund workflow where applicable.')
    if action=='cancel' and customer:row.state='cancelled'
    elif action in ('consent','withdraw') and recipient and row.kind=='parcel':
        row.consent='accepted' if action=='consent' else 'withdrawn'
        if action=='withdraw':row.state='cancelled'
    elif action=='assign' and operations and row.kind=='request':
        row.merchant=get_object_or_404(Merchant,pk=merchant,campus=row.campus,approved=True,active=True)
        row.state='open'  # previous quotes cannot be accepted after reassignment/version change
    elif action in ('eligible','decline') and operations and row.kind=='parcel':
        if actor.pk in (row.customer_id,row.recipient_id):raise PermissionDenied('Independent operations review required.')
        policy=get_object_or_404(ParcelPolicy,campus=row.campus,enabled=True)
        if not note.strip():raise ValidationError('Record the policy decision.')
        if action=='eligible' and (row.consent!='accepted' or not row.campus.internal_runner_allowed):raise Conflict('Campus permission and recipient consent are required.')
        row.policy_snapshot=dict(allowed_contents=policy.allowed_contents,instructions=policy.instructions)
        row.review_note=note;row.state='eligible' if action=='eligible' else 'declined'
    else:raise PermissionDenied()
    row.version+=1;row.save()
    event(actor,row.campus_id,f'request:{row.pk}',action)
    return row


@transaction.atomic
def offer_quote(actor,pk,version,lines,valid_until):
    row=get_object_or_404(SourcingRequest.objects.select_for_update(),pk=pk)
    if row.kind!='request' or not row.merchant_id or row.merchant.owner_id!=actor.pk or not has_campus_role(actor,row.campus_id,'merchant'):raise PermissionDenied()
    if row.version!=version or row.state not in ('open','quoted'):raise Conflict('Refresh the open request before quoting.')
    if valid_until<=timezone.now():raise ValidationError('Quote validity must be in the future.')
    items=items_snapshot(row.merchant,lines)
    row.version+=1;row.state='quoted';row.save(update_fields=['version','state'])
    quote=Quote.objects.create(request=row,revision=row.version,items=items,total_kobo=sum(i['unit_kobo']*i['quantity'] for i in items),valid_until=valid_until,created_by=actor)
    event(actor,row.campus_id,f'quote:{quote.pk}','quote_offered')
    return quote


@transaction.atomic
def accept_quote(actor,pk,quote_id,version,key,delivery=None):
    row=get_object_or_404(SourcingRequest.objects.select_for_update(of=('self',)).select_related('campus'),pk=pk,customer=actor)
    if not has_campus_role(actor,row.campus_id,'customer'):raise PermissionDenied()
    quote=get_object_or_404(Quote,pk=quote_id,request=row)
    if row.order_id:
        if row.order.idempotency_key!=key or row.version!=version or quote.revision!=version:raise Conflict('This request already has an order.')
        return reserve_snapshot(actor,row.campus,{'items':quote.items},key,delivery,f'quote:{quote.pk}')
    if row.state!='quoted' or row.version!=version or quote.revision!=version or quote.valid_until<=timezone.now():raise Conflict('Quote expired or changed; request a refreshed quote.')
    order,created=reserve_snapshot(actor,row.campus,{'items':quote.items},key,delivery,f'quote:{quote.pk}')
    row.order=order;row.state='ordered';row.save(update_fields=['order','state'])
    event(actor,row.campus_id,f'quote:{quote.pk}','quote_accepted')
    return order,created
