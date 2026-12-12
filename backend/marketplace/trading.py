from zoneinfo import ZoneInfo
from django.db.models import Q,F,Exists,OuterRef
from django.utils import timezone
from .models import MerchantHours
ZONE=ZoneInfo('Africa/Lagos')
def live_hours(moment=None):
    local=(moment or timezone.now()).astimezone(ZONE);day=local.weekday();clock=local.time().replace(tzinfo=None)
    return Q(day=day,opens_at__lt=F('closes_at'),opens_at__lte=clock,closes_at__gt=clock)|Q(day=day,opens_at__gt=F('closes_at'),opens_at__lte=clock)|Q(day=(day-1)%7,opens_at__gt=F('closes_at'),closes_at__gt=clock)
def trading_condition(prefix='',reference='pk',moment=None):
    windows=MerchantHours.objects.filter(merchant_id=OuterRef(reference)).filter(live_hours(moment))
    return Q(**{prefix+'accepting_orders':True})&(Q(**{prefix+'schedule_enabled':False})|Q(Exists(windows)))
def is_accepting(merchant,moment=None):
    return merchant.accepting_orders and (not merchant.schedule_enabled or merchant.hours.filter(live_hours(moment)).exists())
