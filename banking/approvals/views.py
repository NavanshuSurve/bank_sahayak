"""Approval-window endpoints.

These routes are the isolated human node: they require the customer's own
authenticated session and accept the password/OTP directly. The AI has no
tool that can reach them, and their request bodies are never echoed into AI
context.
"""

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema

from banking.api_contract_serializers import ErrorResponseSerializer
from banking.common import error_response, get_linked_customer
from banking.throttles import ApprovalVerificationThrottle

from . import services
from .exceptions import ApprovalError
from .serializers import (
    ApprovalApproveSerializer,
    ApprovalDenySerializer,
    ApprovalOTPResponseSerializer,
    ApprovalResultSerializer,
    ApprovalReviewSerializer,
)


def _customer_or_error(request):
    customer = get_linked_customer(request)
    if customer is None:
        return None, error_response(
            "No banking customer is linked to this login.",
            status.HTTP_403_FORBIDDEN,
            "PERMISSION_DENIED",
        )
    return customer, None


def _approval_error(exc):
    return error_response(exc.detail, exc.status_code, exc.code)


@extend_schema(
    operation_id="approval_detail",
    responses={
        200: ApprovalReviewSerializer,
        403: ErrorResponseSerializer,
        404: ErrorResponseSerializer,
    },
    tags=["Approvals"],
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def approval_detail(request, approval_id):
    """Deterministic review data for the approval window."""
    customer, error = _customer_or_error(request)
    if error:
        return error

    try:
        approval = services.get_approval(
            approval_id,
            customer=customer,
            user=request.user,
        )
    except ApprovalError as exc:
        return _approval_error(exc)

    return Response(ApprovalReviewSerializer(services.review(approval)).data)


@extend_schema(
    operation_id="approval_request_otp",
    request=None,
    responses={
        200: ApprovalOTPResponseSerializer,
        403: ErrorResponseSerializer,
        404: ErrorResponseSerializer,
        409: ErrorResponseSerializer,
    },
    tags=["Approvals"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ApprovalVerificationThrottle])
def approval_request_otp(request, approval_id):
    """Deliver a fresh OTP for a pending approval."""
    customer, error = _customer_or_error(request)
    if error:
        return error

    try:
        approval = services.request_otp(
            approval_id,
            customer=customer,
            user=request.user,
        )
    except ApprovalError as exc:
        return _approval_error(exc)

    return Response(
        ApprovalOTPResponseSerializer(
            {
                "approval_id": approval.approval_id,
                "otp_sent": True,
                "expires_at": approval.otp_expires_at,
            }
        ).data
    )


@extend_schema(
    operation_id="approval_approve",
    request=ApprovalApproveSerializer,
    responses={
        200: ApprovalResultSerializer,
        400: ErrorResponseSerializer,
        403: ErrorResponseSerializer,
        404: ErrorResponseSerializer,
        409: ErrorResponseSerializer,
    },
    tags=["Approvals"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ApprovalVerificationThrottle])
def approval_approve(request, approval_id):
    """Verify the customer's credentials and execute the approved operation."""
    customer, error = _customer_or_error(request)
    if error:
        return error

    serializer = ApprovalApproveSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        approval = services.approve(
            approval_id,
            customer=customer,
            user=request.user,
            **serializer.validated_data,
        )
    except ApprovalError as exc:
        return _approval_error(exc)

    return Response(
        ApprovalResultSerializer(services.approval_result(approval)).data
    )


@extend_schema(
    operation_id="approval_deny",
    request=ApprovalDenySerializer,
    responses={
        200: ApprovalResultSerializer,
        403: ErrorResponseSerializer,
        404: ErrorResponseSerializer,
    },
    tags=["Approvals"],
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approval_deny(request, approval_id):
    """Cancel a pending approval without executing it."""
    customer, error = _customer_or_error(request)
    if error:
        return error

    serializer = ApprovalDenySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        approval = services.deny(
            approval_id,
            customer=customer,
            user=request.user,
            reason=serializer.validated_data.get("reason", ""),
        )
    except ApprovalError as exc:
        return _approval_error(exc)

    return Response(
        ApprovalResultSerializer(services.approval_result(approval)).data
    )
