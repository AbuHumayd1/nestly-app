from django.urls import path
from .views import Orders,OrderDetail,TestPaymentWebhook,Reconciliation
urlpatterns=[
 path("orders/",Orders.as_view()),
 path("orders/<uuid:pk>/",OrderDetail.as_view()),
 path("payments/test/webhook/",TestPaymentWebhook.as_view()),
 path("campuses/<slug:slug>/reconciliation/",Reconciliation.as_view()),
]

from .guest_views import OwnedPaymentLinks,RevokePaymentLink,guest_session,GuestPublic,GuestPay,private_view
urlpatterns += [
 path('orders/<uuid:pk>/payment-links/',private_view(OwnedPaymentLinks.as_view())),
 path('payment-links/<uuid:pk>/revoke/',private_view(RevokePaymentLink.as_view())),
 path('payment-links/session/',private_view(guest_session)),
 path('payment-links/resolve/',private_view(GuestPublic.as_view())),
 path('payment-links/simulate/',private_view(GuestPay.as_view())),
]
