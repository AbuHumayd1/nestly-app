from django.urls import path
from . import views
urlpatterns=[
 path("delivery-batches/",views.Batches.as_view()),
 path("deliveries/",views.Deliveries.as_view()),
 path("deliveries/<int:pk>/",views.DeliveryDetail.as_view()),
 path("campuses/<slug:slug>/collection-points/",views.Points.as_view()),
 path("campuses/<slug:slug>/runner/",views.MyRunner.as_view()),
 path("campuses/<slug:slug>/runners/",views.Runners.as_view()),
 path("runners/<int:pk>/verify/",views.VerifyRunner.as_view()),
]
