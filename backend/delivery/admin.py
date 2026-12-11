from django.contrib import admin
from .models import Runner,Delivery,DeliveryEvent
class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False
    def has_delete_permission(self,request,obj=None):return False
@admin.register(Runner)
class RunnerAdmin(ReadOnly):
    list_display=("user","campus","verified","available")
@admin.register(Delivery)
class DeliveryAdmin(ReadOnly):
    list_display=("order","state","runner","point","updated_at")
    list_filter=("state",)
@admin.register(DeliveryEvent)
class DeliveryEventAdmin(ReadOnly):
    list_display=("delivery","action","actor","created_at")
