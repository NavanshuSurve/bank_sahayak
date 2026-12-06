from django.urls import include, path

from . import auth_views

urlpatterns = [
    
    path("auth/me/", auth_views.me, name="me"),
    path("", include("banking.accounts.urls")),
    path("", include("banking.transactions.urls")),
    path("", include("banking.loans.urls")),
    path("", include("banking.service_requests.urls")),
    path("", include("banking.cards.urls")),
    path("", include("banking.beneficiaries.urls")),
    path("", include("banking.approvals.urls")),
]


