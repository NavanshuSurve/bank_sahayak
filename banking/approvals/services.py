"""Human-in-the-loop approval services.

The AI can create an approval request but can never verify or consume it:
password and OTP checks run here, against the authenticated user's own
credentials, and the approval row is locked and marked consumed around the
banking operation so a request can move money at most once.
"""

import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.utils.encoders import JSONEncoder

from banking.idempotency import request_fingerprint
from banking.services import OperationError

from . import otp as otp_delivery
from .exceptions import (
    ApprovalError,
    ApprovalExpired,
    ApprovalLocked,
    ApprovalNotFound,
    ApprovalPolicyViolation,
    ApprovalStateInvalid,
    ApprovalVerificationFailed,
)
from .execution import execute_operation
from .models import ApprovalEvent, ApprovalRequest
from .policy import (
    auth_requirements,
    build_review,
    get_expiry_delta,
    get_operation,
    run_preflight,
)


TERMINAL_STATUSES = {
    ApprovalRequest.Status.DENIED,
    ApprovalRequest.Status.EXPIRED,
    ApprovalRequest.Status.EXECUTED,
    ApprovalRequest.Status.FAILED,
}

REPLAYABLE_STATUSES = {
    ApprovalRequest.Status.EXECUTED,
    ApprovalRequest.Status.FAILED,
}


def _json_safe(value):
    return json.loads(json.dumps(value, cls=JSONEncoder))


def _event(approval, event_type, *, actor=None, metadata=None):
    ApprovalEvent.objects.create(
        approval=approval,
        event_type=event_type,
        actor=actor,
        metadata=metadata or {},
    )


def get_user_for_customer(customer):
    profile = getattr(customer, "login_profile", None)
    if profile is None:
        raise ApprovalError(
            "No login is linked to this customer.",
            code="APPROVAL_NO_LOGIN",
            status_code=403,
        )
    return profile.user


def create_approval(*, customer, operation, payload, channel="chat"):
    """Create a pending approval owned by the customer's login.

    An unexpired pending approval for the same operation and payload is
    reused, so a duplicated model action cannot show the customer two
    approval windows for one instruction.
    """
    spec = get_operation(operation)
    normalized = _json_safe(payload)
    run_preflight(operation, normalized, customer)
    user = get_user_for_customer(customer)
    payload_hash = request_fingerprint(operation, normalized)

    with transaction.atomic():
        # Serialize approval creation per user so two concurrent
        # identical requests cannot both create a pending approval.
        get_user_model().objects.select_for_update().get(pk=user.pk)

        existing = (
            ApprovalRequest.objects
            .filter(
                user=user,
                operation=operation,
                payload_hash=payload_hash,
                status=ApprovalRequest.Status.PENDING,
                expires_at__gt=timezone.now(),
            )
            .order_by("created_at")
            .first()
        )
        if existing is not None:
            return existing

        approval = ApprovalRequest.objects.create(
            user=user,
            customer=customer,
            operation=operation,
            risk_tier=spec["risk_tier"],
            channel=channel,
            payload=normalized,
            payload_hash=payload_hash,
            expires_at=timezone.now() + get_expiry_delta(operation),
        )
        _event(approval, ApprovalEvent.Type.CREATED, actor=user)

    return approval


def _expire_if_needed(approval):
    if (
        approval.status == ApprovalRequest.Status.PENDING
        and approval.expires_at <= timezone.now()
    ):
        approval.status = ApprovalRequest.Status.EXPIRED
        approval.save(update_fields=["status", "updated_at"])
        _event(approval, ApprovalEvent.Type.EXPIRED)


def get_approval(approval_id, *, customer=None, user=None):
    queryset = ApprovalRequest.objects.select_related("customer")
    if customer is not None:
        queryset = queryset.filter(customer=customer)
    if user is not None:
        queryset = queryset.filter(user=user)

    approval = queryset.filter(approval_id=approval_id).first()
    if approval is None:
        raise ApprovalNotFound("Approval request not found.")

    _expire_if_needed(approval)
    return approval


def _locked_approval(approval_id, *, customer, user):
    approval = (
        ApprovalRequest.objects.select_for_update()
        .select_related("customer")
        .filter(
            approval_id=approval_id,
            customer=customer,
            user=user,
        )
        .first()
    )
    if approval is None:
        raise ApprovalNotFound("Approval request not found.")

    _expire_if_needed(approval)
    return approval


def _ensure_pending(approval):
    if approval.status == ApprovalRequest.Status.EXPIRED:
        raise ApprovalExpired("This approval request has expired.")
    if approval.status != ApprovalRequest.Status.PENDING:
        raise ApprovalStateInvalid(
            "This approval request is no longer pending."
        )


def request_otp(approval_id, *, customer, user):
    """Issue a new OTP for a pending approval. Requires the approval owner."""
    with transaction.atomic():
        approval = _locked_approval(
            approval_id,
            customer=customer,
            user=user,
        )
        _ensure_pending(approval)

        requirements = auth_requirements(approval.risk_tier)
        if not requirements["otp_required"]:
            raise ApprovalStateInvalid(
                "This operation does not use an OTP.",
                code="APPROVAL_OTP_NOT_REQUIRED",
            )

        if approval.otp_sent_count >= settings.APPROVAL_OTP_MAX_SENDS:
            raise ApprovalLocked(
                "No more OTPs can be sent for this approval."
            )

        code = otp_delivery.generate_otp()
        approval.otp_hash = make_password(code)
        approval.otp_expires_at = timezone.now() + timedelta(
            seconds=settings.APPROVAL_OTP_TTL_SECONDS
        )
        approval.otp_attempts = 0
        approval.otp_sent_count += 1
        approval.save(
            update_fields=[
                "otp_hash",
                "otp_expires_at",
                "otp_attempts",
                "otp_sent_count",
                "updated_at",
            ]
        )
        _event(approval, ApprovalEvent.Type.OTP_REQUESTED, actor=user)

        otp_delivery.get_otp_backend().send(
            user=user,
            approval=approval,
            code=code,
        )

    return approval


def _password_matches(user, password):
    if not password:
        return False
    return authenticate(
        username=user.get_username(),
        password=password,
    ) is not None


def _otp_matches(approval, code):
    if not code or not approval.otp_hash:
        return False
    if (
        approval.otp_expires_at is None
        or approval.otp_expires_at <= timezone.now()
    ):
        return False
    if approval.otp_attempts >= settings.APPROVAL_OTP_MAX_ATTEMPTS:
        return False

    if not check_password(code, approval.otp_hash):
        approval.otp_attempts += 1
        approval.save(update_fields=["otp_attempts", "updated_at"])
        return False

    # Single use: clear the OTP as soon as it verifies.
    approval.otp_hash = None
    approval.otp_expires_at = None
    approval.save(
        update_fields=["otp_hash", "otp_expires_at", "updated_at"]
    )
    return True


def _record_auth_failure(approval, *, user, factor):
    approval.auth_attempts += 1
    locked = approval.auth_attempts >= settings.APPROVAL_AUTH_MAX_ATTEMPTS
    if locked:
        approval.status = ApprovalRequest.Status.DENIED

    approval.save(update_fields=["auth_attempts", "status", "updated_at"])
    _event(
        approval,
        ApprovalEvent.Type.AUTH_FAILED,
        actor=user,
        metadata={"factor": factor, "locked": locked},
    )
    if locked:
        _event(
            approval,
            ApprovalEvent.Type.DENIED,
            actor=user,
            metadata={"reason": "attempt_limit"},
        )


def approve(
    approval_id,
    *,
    customer,
    user,
    password=None,
    otp=None,
    confirm=False,
):
    """Verify the human credentials and, on success, execute the operation.

    Verification and execution are separate transactions: failed attempts are
    persisted, while execution stores its receipt in the same transaction as
    the banking operation. Verification errors are raised only after their
    transaction commits, so attempt counters and lockouts are never rolled
    back.
    """
    pending_error = None

    with transaction.atomic():
        approval = _locked_approval(
            approval_id,
            customer=customer,
            user=user,
        )

        # A repeated call after execution replays the stored receipt instead
        # of running the operation again.
        if approval.status in REPLAYABLE_STATUSES:
            return approval

        if approval.status == ApprovalRequest.Status.EXPIRED:
            pending_error = ApprovalExpired(
                "This approval request has expired."
            )
        elif approval.status != ApprovalRequest.Status.PENDING:
            pending_error = ApprovalStateInvalid(
                "This approval request is no longer pending."
            )

        if pending_error is None and (
            approval.auth_attempts >= settings.APPROVAL_AUTH_MAX_ATTEMPTS
        ):
            pending_error = ApprovalLocked(
                "This approval request is locked."
            )

        requirements = auth_requirements(approval.risk_tier)

        if (
            pending_error is None
            and requirements["confirm_required"]
            and not confirm
        ):
            pending_error = ApprovalError(
                "Explicit confirmation is required.",
                code="APPROVAL_CONFIRMATION_REQUIRED",
                status_code=400,
            )

        if (
            pending_error is None
            and requirements["otp_required"]
            and not approval.otp_hash
        ):
            pending_error = ApprovalStateInvalid(
                "Request an OTP before approving.",
                code="APPROVAL_OTP_REQUIRED",
            )

        if pending_error is None:
            failure = None
            if (
                requirements["password_required"]
                and not _password_matches(user, password)
            ):
                failure = "password"
            elif (
                requirements["otp_required"]
                and not _otp_matches(approval, otp)
            ):
                failure = "otp"

            if failure is not None:
                _record_auth_failure(approval, user=user, factor=failure)
                pending_error = ApprovalVerificationFailed(
                    "Approval verification failed."
                )
            else:
                approval.status = ApprovalRequest.Status.APPROVED
                approval.approved_at = timezone.now()
                approval.save(
                    update_fields=["status", "approved_at", "updated_at"]
                )
                _event(
                    approval,
                    ApprovalEvent.Type.APPROVED,
                    actor=user,
                )

    if pending_error is not None:
        raise pending_error

    return execute_approval(approval.approval_id)


def _mark_failed(approval, *, status_code, data):
    approval.status = ApprovalRequest.Status.FAILED
    approval.result_status = status_code
    approval.result_data = _json_safe(data)
    approval.consumed_at = timezone.now()
    approval.save(
        update_fields=[
            "status",
            "result_status",
            "result_data",
            "consumed_at",
            "updated_at",
        ]
    )
    _event(
        approval,
        ApprovalEvent.Type.FAILED,
        metadata={"code": data.get("code")},
    )


def execute_approval(approval_id):
    """Execute an approved operation at most once and store its receipt."""
    with transaction.atomic():
        approval = (
            ApprovalRequest.objects.select_for_update()
            .select_related("customer")
            .get(approval_id=approval_id)
        )

        if approval.status in REPLAYABLE_STATUSES:
            return approval
        if approval.status != ApprovalRequest.Status.APPROVED:
            raise ApprovalStateInvalid(
                "This approval request is not ready for execution."
            )

        # Serialize executions per user so daily-limit revalidation cannot
        # race with another approval for the same customer.
        get_user_model().objects.select_for_update().get(pk=approval.user_id)

        try:
            run_preflight(
                approval.operation,
                approval.payload,
                approval.customer,
            )
            result_status, result_data = execute_operation(approval)
        except ApprovalPolicyViolation as exc:
            _mark_failed(
                approval,
                status_code=exc.status_code,
                data={"code": exc.code, "error": exc.detail},
            )
            return approval
        except OperationError as exc:
            _mark_failed(
                approval,
                status_code=exc.status_code,
                data={"code": exc.code, "error": exc.detail},
            )
            return approval
        except DRFValidationError as exc:
            _mark_failed(
                approval,
                status_code=400,
                data={"code": "VALIDATION_ERROR", "error": exc.detail},
            )
            return approval

        approval.status = ApprovalRequest.Status.EXECUTED
        approval.result_status = result_status
        approval.result_data = _json_safe(result_data)
        approval.consumed_at = timezone.now()
        approval.save(
            update_fields=[
                "status",
                "result_status",
                "result_data",
                "consumed_at",
                "updated_at",
            ]
        )
        _event(approval, ApprovalEvent.Type.EXECUTED)

    return approval


def deny(approval_id, *, customer, user, reason=""):
    with transaction.atomic():
        approval = _locked_approval(
            approval_id,
            customer=customer,
            user=user,
        )
        if approval.status in TERMINAL_STATUSES:
            return approval

        approval.status = ApprovalRequest.Status.DENIED
        approval.save(update_fields=["status", "updated_at"])
        _event(
            approval,
            ApprovalEvent.Type.DENIED,
            actor=user,
            metadata={"reason": reason[:250]} if reason else {},
        )

    return approval


def review(approval):
    return build_review(approval)


def approval_result(approval):
    """Minimal outcome payload for the approval window and AI follow-up."""
    terminal = approval.status in TERMINAL_STATUSES
    return {
        "approval_id": str(approval.approval_id),
        "operation": approval.operation,
        "status": approval.status,
        "receipt": approval.result_data,
        "follow_up": (
            {
                "approval_id": str(approval.approval_id),
                "endpoint": "/api/ai/approval-summary/",
            }
            if terminal
            else None
        ),
    }
