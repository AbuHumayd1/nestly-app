from django.urls import path
from . import views
urlpatterns=[path('experience/cases/',views.Cases.as_view()),path('experience/cases/<int:pk>/',views.CaseDetail.as_view()),path('campuses/<slug:slug>/runner-summary/',views.RunnerSummary.as_view())]
