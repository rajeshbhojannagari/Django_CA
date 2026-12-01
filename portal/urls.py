from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', auth_views.LoginView.as_view(template_name='portal/login.html'), name='login'),
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('officer/', views.officer_dashboard, name='officer_dashboard'),
    path('enterprises/', views.enterprise_list_create, name='enterprises'),
    path('approvals/', views.approvals_list, name='approvals_list'),
    path('approvals/apply/', views.approval_apply, name='approval_apply'),
    path('approvals/<int:pk>/', views.approval_detail, name='approval_detail'),
    path('approvals/<int:pk>/certificate/', views.approval_certificate, name='approval_certificate'),
    path('compliance/', views.compliance_center, name='compliance_center'),
    path('schemes/', views.schemes_directory, name='schemes_directory'),
    path('schemes/<int:scheme_id>/apply/', views.scheme_apply, name='scheme_apply'),
    path('support/', views.support_tickets, name='support_tickets'),
]
