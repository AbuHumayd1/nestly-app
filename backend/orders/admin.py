from django.contrib import admin
from .models import Order,OrderLine,Payment,PaymentEvent
class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False
@admin.register(Order)
class OrderAdmin(ReadOnly):
    list_display=("id","campus","merchant","state","total_kobo","created_at")
    list_filter=("state","campus")
    search_fields=("id","customer__username")
@admin.register(Payment)
class PaymentAdmin(ReadOnly):
    list_display=("reference","order","amount_kobo","state")
    list_filter=("state",)
@admin.register(PaymentEvent)
class EventAdmin(ReadOnly):
    list_display=("event_id","payment","outcome","created_at")
    list_filter=("outcome",)
admin.site.register(OrderLine,ReadOnly)
