from django.urls import path

from . import views

urlpatterns = [
    path("beneficiaries/me/", views.beneficiary_list, name="beneficiary-list"),
    path("beneficiaries/<str:beneficiary_id>/", views.beneficiary_detail, name="beneficiary-detail"),
    path("beneficiaries/<str:beneficiary_id>/resolve/", views.beneficiary_resolve, name="beneficiary-resolve"),
]
