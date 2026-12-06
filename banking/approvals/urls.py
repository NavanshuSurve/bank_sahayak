from django.urls import path

from . import views

urlpatterns = [
    path(
        "approvals/<uuid:approval_id>/",
        views.approval_detail,
        name="approval-detail",
    ),
    path(
        "approvals/<uuid:approval_id>/otp/",
        views.approval_request_otp,
        name="approval-request-otp",
    ),
    path(
        "approvals/<uuid:approval_id>/approve/",
        views.approval_approve,
        name="approval-approve",
    ),
    path(
        "approvals/<uuid:approval_id>/deny/",
        views.approval_deny,
        name="approval-deny",
    ),
]
