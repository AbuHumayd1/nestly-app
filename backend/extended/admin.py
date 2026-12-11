from django.contrib import admin
from finance.admin import ReadOnly
from .models import Bundle,BundleItem,BundleReservation,Gift,ParcelPolicy,SourcingRequest,Quote,ServiceEvent
for model in (Bundle,BundleItem,BundleReservation,Gift,ParcelPolicy,SourcingRequest,Quote,ServiceEvent):
    admin.site.register(model,ReadOnly)
