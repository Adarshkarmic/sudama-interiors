from django.urls import path
from . import views

app_name = "invoices"

urlpatterns = [
    path("login/", views.billing_login, name="login"),
    path("logout/", views.billing_logout, name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("new/", views.create_invoice, name="create"),
    path("invoices/", views.invoice_list, name="list"),
    path("invoices/<uuid:pk>/", views.invoice_detail, name="detail"),
    path("invoices/<uuid:pk>/pdf/", views.invoice_pdf, name="pdf"),
    path("settings/", views.business_settings, name="settings"),
]
