from django.urls import path
from .views import Orders,OrderDetail,TestPaymentWebhook,Reconciliation
urlpatterns=[
 path("orders/",Orders.as_view()),
 path("orders/<uuid:pk>/",OrderDetail.as_view()),
 path("payments/test/webhook/",TestPaymentWebhook.as_view()),
 path("campuses/<slug:slug>/reconciliation/",Reconciliation.as_view()),
]
