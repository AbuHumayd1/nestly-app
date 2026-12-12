from django.urls import path
from . import views
urlpatterns=[path('experience/cases/',views.Cases.as_view()),path('experience/cases/<int:pk>/',views.CaseDetail.as_view()),path('campuses/<slug:slug>/runner-summary/',views.RunnerSummary.as_view())]

from . import operations as ops
urlpatterns += [path('experience/scope/',ops.Scope.as_view()),path('experience/campuses/<slug:slug>/profile/',ops.CampusProfile.as_view()),path('experience/campuses/<slug:slug>/dashboard/',ops.Dashboard.as_view()),path('experience/campuses/<slug:slug>/orders/',ops.OrderMonitor.as_view()),path('experience/campuses/<slug:slug>/merchants/',ops.Merchants.as_view()),path('experience/campuses/<slug:slug>/merchants/<int:pk>/',ops.MerchantControl.as_view()),path('experience/campuses/<slug:slug>/runners/',ops.RunnerManagement.as_view()),path('experience/campuses/<slug:slug>/audit/',ops.Audit.as_view()),path('experience/campuses/<slug:slug>/reconciliation/',ops.Reconciliation.as_view()),path('experience/campuses/<slug:slug>/report.pdf',ops.ExecutiveReport.as_view())]
