from django.contrib import admin
from .models import Merchant, Product, Nomination
@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = ("name", "campus", "approved", "active", "featured")
    list_filter = ("campus", "approved", "active")
    search_fields = ("name",)
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "merchant", "price_kobo", "stock", "active")
    readonly_fields = ("version",)
    def has_change_permission(self, request, obj=None):
        return False
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Nomination)
class NominationAdmin(admin.ModelAdmin):
    list_display = ("name", "campus", "student", "created_at")
    readonly_fields = ("name", "campus", "student", "contact", "created_at")
    def has_add_permission(self, request):
        return False
