from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("accounts/login/", LoginView.as_view(template_name="web/login.html", redirect_authenticated_user=True), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("reports/", views.reports, name="reports"),
    path("reports/campaigns/<int:pk>/", views.campaign_report, name="campaign_report"),
]
