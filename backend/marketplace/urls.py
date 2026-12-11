from django.urls import path
from . import views
from .session import session
urlpatterns = [
    path('session/', session),
    path('campuses/<slug:slug>/nominations/', views.CampusNomination.as_view()),
    path('merchant/<int:pk>/products/<int:product_id>/image/', views.ProductImage.as_view()),
    path("campuses/", views.PublicCampuses.as_view()),
    path("campuses/<slug:slug>/", views.PublicCampus.as_view()),
    path("campuses/<slug:slug>/merchants/", views.PublicMerchants.as_view()),
    path("campuses/<slug:slug>/merchants/<int:pk>/", views.PublicMerchant.as_view()),
    path("campuses/<slug:slug>/products/", views.PublicProducts.as_view()),
    path("campuses/<slug:slug>/products/<int:pk>/", views.PublicProduct.as_view()),
    path("merchant/", views.MyMerchants.as_view()),
    path("merchant/<int:pk>/products/", views.ManageProducts.as_view()),
    path("merchant/<int:pk>/products/<int:product_id>/", views.UpdateProduct.as_view()),
]
