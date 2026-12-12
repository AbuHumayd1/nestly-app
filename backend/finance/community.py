from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from django.contrib.auth import get_user_model
from accounts.permissions import has_campus_role
from orders.models import Order
from orders.services import Conflict
from .models import Sponsorship, CommunityEvent, RewardPolicy, Referral, ReferralCode, RewardEntry, Ambassador


def audit(actor,campus,subject,action):
    CommunityEvent.objects.create(actor=actor,campus_id=campus,subject=str(subject),action=action)


@transaction.atomic
def invite_sponsor(actor,order_id,username):
    order=get_object_or_404(Order.objects.select_for_update(),pk=order_id,customer=actor)
    if not has_campus_role(actor,order.campus_id,"customer"):raise PermissionDenied()
    if order.state!="pending" or order.expires_at<=timezone.now():raise Conflict("Only a current unpaid cart can be shared.")
    from orders.models import GuestPaymentLink
    if GuestPaymentLink.objects.filter(order=order,state='active',expires_at__gt=timezone.now()).exists():raise Conflict('Revoke the guest payment link before inviting a named sponsor.')
    sponsor=get_object_or_404(get_user_model(),username=username,is_active=True)
    if sponsor.pk in (actor.pk,order.merchant.owner_id):raise ValidationError("Choose an independent sponsor.")
    row,created=Sponsorship.objects.get_or_create(order=order,defaults={"sponsor":sponsor})
    if not created and row.sponsor_id!=sponsor.pk:raise Conflict("This cart already has a sponsor invitation.")
    if created:audit(actor,order.campus_id,order.pk,"sponsor_invited_customer_consent")
    return row


@transaction.atomic
def sponsorship_action(actor,pk,action):
    existing=get_object_or_404(Sponsorship,pk=pk)
    order=Order.objects.select_for_update().get(pk=existing.order_id)
    row=Sponsorship.objects.select_for_update().get(pk=pk)
    if actor.pk not in (row.sponsor_id,order.customer_id) or not actor.is_active:raise PermissionDenied()
    if order.state!="pending" or order.expires_at<=timezone.now():raise Conflict("Payment attribution is frozen after payment or expiry.")
    if action=="accept" and actor.pk==row.sponsor_id:
        if row.state not in ("invited","accepted"):raise Conflict("Invitation has been revoked.")
        row.state="accepted";row.consented_at=timezone.now()
    elif action=="revoke":
        row.state="revoked"
    else:raise PermissionDenied()
    row.save(update_fields=["state","consented_at"])
    audit(actor,order.campus_id,order.pk,"sponsor_"+action)
    return row


@transaction.atomic
def attach_referral(actor,campus,code):
    # Serialize attribution with all other referral claims for this customer.
    referral_code=get_object_or_404(ReferralCode,code=code)
    list(get_user_model().objects.select_for_update().filter(pk__in=[actor.pk,referral_code.user_id]).order_by("pk"))
    if not has_campus_role(actor,campus.pk,"customer"):raise PermissionDenied()
    referrer=referral_code.user
    if referrer.pk==actor.pk or not has_campus_role(referrer,campus.pk,"customer"):
        raise ValidationError("Referral must be from another active campus customer.")
    existing=Referral.objects.filter(customer=actor).first()
    if existing:
        if existing.referrer_id!=referrer.pk or existing.campus_id!=campus.pk:raise Conflict("Referral is already attributed.")
        return existing
    if Order.objects.filter(customer=actor,state="paid").exists():raise Conflict("Referral must precede verified purchases.")
    chain=referrer.pk
    seen={actor.pk}
    for _ in range(100):
        if chain in seen:raise Conflict("Circular referral attribution is not allowed.")
        seen.add(chain)
        parent=Referral.objects.filter(customer_id=chain).values_list("referrer_id",flat=True).first()
        if not parent:break
        chain=parent
    else:raise Conflict("Referral chain requires review.")
    row=Referral.objects.create(customer=actor,referrer=referrer,campus=campus)
    audit(actor,campus.pk,row.pk,"referral_attributed_no_reward")
    return row


def award_activity(order):
    # An anonymous capability cannot establish independent payer identity.
    # Do not award activity/referral points from unverifiable guest payments.
    if hasattr(order.payment,'guest_attribution'):return
    # Same deterministic user lock order as attribution, including the reward recipient.
    # This avoids a foreign-key lock cycle with a simultaneous referral claim.
    referral=Referral.objects.filter(customer=order.customer,campus_id=order.campus_id).first()
    recipients=[order.customer_id]+([referral.referrer_id] if referral else [])
    list(get_user_model().objects.select_for_update().filter(pk__in=recipients).order_by("pk"))
    policy=RewardPolicy.objects.filter(campus_id=order.campus_id,enabled=True).first()
    if not policy or order.state!="paid" or order.payment.state!="verified" or order.delivery.state!="delivered" or order.refunds.filter(state__in=["requested","simulated"]).exists():return
    if order.payment.amount_kobo!=order.total_kobo or order.payment.currency!="NGN":return
    related={order.merchant.owner_id,order.delivery.runner.user_id}
    payer=order.payment.payer_id or order.customer_id
    if order.customer_id in related or payer in related:return
    if policy.order_points:
        RewardEntry.objects.get_or_create(order=order,beneficiary=order.customer,kind="activity",defaults={"points":policy.order_points})
    referral=Referral.objects.select_for_update().filter(customer=order.customer,campus_id=order.campus_id).first()
    # Sponsored payments cannot qualify referrals: prevents shared-payer farming.
    if not referral or referral.qualifying_order_id or payer!=order.customer_id or referral.referrer_id in related or referral.referrer_id==payer:return
    if not has_campus_role(referral.referrer,order.campus_id,"customer"):return
    referral.qualifying_order=order;referral.save(update_fields=["qualifying_order"])
    if policy.referral_points:
        RewardEntry.objects.get_or_create(order=order,beneficiary=referral.referrer,kind="referral",defaults={"points":policy.referral_points})
    audit(order.customer,order.campus_id,order.pk,"verified_activity_reward")


def reverse_activity(order):
    for entry in RewardEntry.objects.filter(order=order,points__gt=0):
        RewardEntry.objects.get_or_create(order=order,beneficiary=entry.beneficiary,kind=entry.kind+"_reversal",defaults={"points":-entry.points})


@transaction.atomic
def ambassador_action(actor,campus,pk=None,action="apply"):
    if action=="apply":
        if not has_campus_role(actor,campus.pk,"customer"):raise PermissionDenied()
        row,_=Ambassador.objects.get_or_create(user=actor,campus=campus)
    else:
        row=get_object_or_404(Ambassador.objects.select_for_update(),pk=pk,campus=campus)
        if not has_campus_role(actor,campus.pk,"operations") or actor.pk==row.user_id:raise PermissionDenied()
        if action not in ("approve","suspend"):raise ValidationError("Unknown ambassador action.")
        row.state="approved" if action=="approve" else "suspended"
        row.reviewed_by=actor;row.save(update_fields=["state","reviewed_by"])
    audit(actor,campus.pk,row.pk,"ambassador_"+action)
    return row
