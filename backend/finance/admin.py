from django.contrib import admin
from .models import Tariff,DeliveryQuote,Earning,Settlement,SettlementItem
from .models import JournalTransfer,Refund,AutomationRun,CommunityEvent,RewardPolicy,ReferralCode,Referral,RewardEntry,Sponsorship,Ambassador,ReconciliationReview
@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    list_display=("campus","mode","enabled","fee_kobo","runner_kobo","commission_bps")
    list_filter=("campus","mode","enabled")
class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False
    def has_delete_permission(self,request,obj=None):return False
for model in (DeliveryQuote,Earning,Settlement,SettlementItem,JournalTransfer,Refund,AutomationRun,CommunityEvent,ReferralCode,Referral,RewardEntry,Sponsorship,Ambassador,ReconciliationReview):
    admin.site.register(model,ReadOnly)

@admin.register(RewardPolicy)
class RewardPolicyAdmin(admin.ModelAdmin):
    list_display=("campus","enabled","order_points","referral_points")
