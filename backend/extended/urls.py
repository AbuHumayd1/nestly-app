from django.urls import path
from . import views
urlpatterns=[
 path('campuses/<slug:slug>/bundles/',views.Bundles.as_view()),
 path('bundles/manage/',views.ManageBundles.as_view()),
 path('bundles/<int:pk>/manage/',views.ManageBundles.as_view()),
 path('bundles/<int:pk>/reserve/',views.ReserveBundle.as_view()),
 path('gifts/',views.Gifts.as_view()),
 path('gifts/<int:pk>/',views.GiftAction.as_view()),
 path('gifts/<int:pk>/record.pdf',views.GiftDocument.as_view()),
 path('service-requests/',views.Requests.as_view()),
 path('service-requests/<int:pk>/',views.RequestAction.as_view()),
 path('service-requests/<int:pk>/quotes/',views.OfferQuote.as_view()),
 path('service-requests/<int:pk>/accept/',views.AcceptQuote.as_view()),
 path('service-requests/<int:pk>/record.pdf',views.RequestDocument.as_view()),
 path('campuses/<slug:slug>/extended-policy/',views.Policy.as_view()),
]
