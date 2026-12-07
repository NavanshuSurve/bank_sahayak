"""Risk tiers, approval policy and deterministic review data.

The policy module owns every decision about *how much* human verification an
operation needs and *what* the approver is shown. The AI never generates the
approval screen content: it is built here from stored, validated payloads.
"""

from datetime import timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.conf import settings
from django.utils import timezone

from banking.accounts.models import Accounts
from banking.models import Beneficiary, BankCard

from . import otp as otp_delivery
from .exceptions import ApprovalError, ApprovalPolicyViolation
from .models import ApprovalRequest

LOW = "LOW"
MEDIUM = "MEDIUM"
HIGH = "HIGH"

RISK_TTL_SECONDS = {
    LOW: 300,
    MEDIUM: 180,
    HIGH: 120,
}

AUTH_REQUIREMENTS = {
    LOW: {
        "confirm_required": True,
        "password_required": False,
        "otp_required": False,
    },
    MEDIUM: {
        "confirm_required": True,
        "password_required": False,
        "otp_required": True,
    },
    HIGH: {
        "confirm_required": True,
        "password_required": True,
        "otp_required": True,
    },
}

OPERATIONS = {
    "transfer": {
        "label": "Money transfer",
        "risk_tier": HIGH,
    },
    "withdrawal": {
        "label": "Cash withdrawal",
        "risk_tier": HIGH,
    },
    "card_block": {
        "label": "Block card",
        "risk_tier": MEDIUM,
    },
    "card_unblock": {
        "label": "Unblock card",
        "risk_tier": MEDIUM,
    },
    "loan_create": {
        "label": "Loan request",
        "risk_tier": MEDIUM,
    },
    "service_request_create": {
        "label": "Service request",
        "risk_tier": LOW,
    },
}

MONEY_OUT_OPERATIONS = {"transfer", "withdrawal"}

ACTIVE_ACCOUNT = "ACTIVE"


def get_operation(operation):
    spec = OPERATIONS.get(operation)
    if spec is None:
        raise ApprovalError(
            "Unsupported operation.",
            code="UNSUPPORTED_OPERATION",
            status_code=400,
        )
    return spec


def get_expiry_delta(operation):
    spec = get_operation(operation)
    return timedelta(seconds=RISK_TTL_SECONDS[spec["risk_tier"]])


def auth_requirements(risk_tier):
    return dict(AUTH_REQUIREMENTS[risk_tier])


def mask_account_number(account_number):
    value = str(account_number or "")
    return f"XXXX{value[-4:]}" if len(value) >= 4 else "XXXX"


def _decimal(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ApprovalPolicyViolation("A valid amount is required.")
    if not amount.is_finite() or amount <= 0:
        raise ApprovalPolicyViolation("Amount must be greater than zero.")
    return amount


def _money(value):
    if value in (None, ""):
        return "Not provided"
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    return f"INR {amount:,.2f}"


def _executed_amount_today(customer):
    """Total money-out amount already executed for the customer today."""
    start_of_day = timezone.localtime().replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    executed = ApprovalRequest.objects.filter(
        customer=customer,
        operation__in=MONEY_OUT_OPERATIONS,
        status=ApprovalRequest.Status.EXECUTED,
        consumed_at__gte=start_of_day,
    ).only("payload")

    total = Decimal("0")
    for approval in executed:
        try:
            total += Decimal(str(approval.payload.get("amount", "0")))
        except (InvalidOperation, TypeError, ValueError):
            continue
    return total


def _enforce_amount_limits(amount, customer):
    if amount > settings.APPROVAL_MAX_OPERATION_AMOUNT:
        raise ApprovalPolicyViolation(
            "Amount exceeds the per-operation limit of "
            f"{settings.APPROVAL_MAX_OPERATION_AMOUNT}."
        )

    already_used = _executed_amount_today(customer)
    if already_used + amount > settings.APPROVAL_DAILY_OPERATION_LIMIT:
        raise ApprovalPolicyViolation(
            "This operation would exceed the customer's daily limit."
        )


def _owned_account(account_number, customer):
    account = Accounts.objects.filter(
        account_number=account_number,
        customer=customer,
    ).first()
    if account is None:
        raise ApprovalPolicyViolation("Account not found.")
    if str(account.account_status).upper() != ACTIVE_ACCOUNT:
        raise ApprovalPolicyViolation("Account is not active.")
    return account


def _check_transfer(payload, customer):
    source = _owned_account(payload.get("from_account_number"), customer)
    destination = Accounts.objects.filter(
        account_number=payload.get("destination_account_number"),
    ).first()
    if destination is None:
        raise ApprovalPolicyViolation("Destination account not found.")
    if destination.pk == source.pk:
        raise ApprovalPolicyViolation(
            "Source and destination accounts must be different."
        )
    if source.currency != destination.currency:
        raise ApprovalPolicyViolation(
            "Source and destination currencies must match."
        )
    if source.balance < _decimal(payload.get("amount")):
        raise ApprovalPolicyViolation("Insufficient funds.")

    warnings = []
    beneficiary = Beneficiary.objects.filter(
        owner_customer=customer,
        destination_account=destination,
    ).first()
    if beneficiary is None:
        warnings.append("Destination is not a saved beneficiary.")
    elif beneficiary.status != Beneficiary.Status.ACTIVE:
        warnings.append(
            f"Saved beneficiary '{beneficiary.display_name}' is inactive."
        )
    return warnings


def _check_withdrawal(payload, customer):
    account = _owned_account(payload.get("account_number"), customer)
    if account.balance < _decimal(payload.get("amount")):
        raise ApprovalPolicyViolation("Insufficient funds.")
    return []


def _check_card_block(payload, customer):
    try:
        card_id = UUID(str(payload.get("card_id")))
    except (TypeError, ValueError, AttributeError):
        raise ApprovalPolicyViolation("Card not found.")

    card = BankCard.objects.filter(
        card_id=card_id,
        account__customer=customer,
    ).first()
    if card is None:
        raise ApprovalPolicyViolation("Card not found.")
    if card.status == BankCard.Status.BLOCKED:
        raise ApprovalPolicyViolation("Card is already blocked.")
    return []


def _check_card_unblock(payload, customer):
    try:
        card_id = UUID(str(payload.get("card_id")))
    except (TypeError, ValueError, AttributeError):
        raise ApprovalPolicyViolation("Card not found.")

    card = BankCard.objects.filter(
        card_id=card_id,
        account__customer=customer,
    ).first()
    if card is None:
        raise ApprovalPolicyViolation("Card not found.")
    if card.status != BankCard.Status.BLOCKED:
        raise ApprovalPolicyViolation("Card is not blocked.")
    return []


OPERATION_CHECKS = {
    "transfer": _check_transfer,
    "withdrawal": _check_withdrawal,
    "card_block": _check_card_block,
    "card_unblock": _check_card_unblock,
}


def run_preflight(operation, payload, customer):
    """Validate policy for an operation and return review warnings.

    Raises ``ApprovalPolicyViolation`` when the operation must not proceed.
    """
    get_operation(operation)

    amount = payload.get("amount")
    if operation in MONEY_OUT_OPERATIONS:
        _enforce_amount_limits(_decimal(amount), customer)

    checker = OPERATION_CHECKS.get(operation)
    return checker(payload, customer) if checker else []


def _destination_label(payload, customer):
    number = payload.get("destination_account_number")
    label = mask_account_number(number)
    beneficiary = Beneficiary.objects.filter(
        owner_customer=customer,
        destination_account__account_number=number,
    ).first()
    if beneficiary is not None:
        label = f"{label} ({beneficiary.display_name})"
    return label


def _detail_rows(approval):
    payload = approval.payload
    operation = approval.operation

    if operation == "transfer":
        return [
            {"label": "Amount", "value": _money(payload.get("amount"))},
            {
                "label": "From account",
                "value": mask_account_number(
                    payload.get("from_account_number")
                ),
            },
            {
                "label": "To account",
                "value": _destination_label(payload, approval.customer),
            },
            {
                "label": "Description",
                "value": payload.get("description") or "Transfer",
            },
        ]

    if operation == "withdrawal":
        return [
            {"label": "Amount", "value": _money(payload.get("amount"))},
            {
                "label": "From account",
                "value": mask_account_number(payload.get("account_number")),
            },
            {
                "label": "Description",
                "value": payload.get("description") or "Cash withdrawal",
            },
        ]

    if operation == "card_block":
        return [
            {
                "label": "Card",
                "value": (
                    f"{payload.get('card_label', 'Card')} "
                    f"XXXX{payload.get('card_last_four', '')}"
                ),
            },
            {"label": "Reason", "value": payload.get("reason")},
        ]

    if operation == "card_unblock":
        return [
            {
                "label": "Card",
                "value": (
                    f"{payload.get('card_label', 'Card')} "
                    f"XXXX{payload.get('card_last_four', '')}"
                ),
            },
            {
                "label": "Previously blocked for",
                "value": payload.get("previous_block_reason") or "Not recorded",
            },
            {"label": "Action", "value": "Restore card to active"},
        ]

    if operation == "loan_create":
        return [
            {"label": "Loan type", "value": payload.get("loan_type")},
            {
                "label": "Principal",
                "value": _money(payload.get("principal_amount")),
            },
            {
                "label": "Interest rate",
                "value": f"{payload.get('annual_interest_rate')}% per year",
            },
            {
                "label": "Tenure",
                "value": f"{payload.get('tenure_months')} months",
            },
        ]

    if operation == "service_request_create":
        return [
            {"label": "Category", "value": payload.get("category")},
            {"label": "Priority", "value": payload.get("priority")},
            {"label": "Description", "value": payload.get("description")},
        ]

    return []


def _review_warnings(approval):
    if approval.status != ApprovalRequest.Status.PENDING:
        return []
    try:
        return run_preflight(
            approval.operation,
            approval.payload,
            approval.customer,
        )
    except ApprovalPolicyViolation as exc:
        return [exc.detail]


def build_review(approval):
    """Deterministic data for the approval window. Never AI-authored."""
    spec = get_operation(approval.operation)
    requirements = auth_requirements(approval.risk_tier)

    return {
        "approval_id": str(approval.approval_id),
        "operation": approval.operation,
        "operation_label": spec["label"],
        "risk_tier": approval.risk_tier,
        "status": approval.status,
        "channel": approval.channel,
        "created_at": approval.created_at,
        "expires_at": approval.expires_at,
        "auth": requirements,
        "details": _detail_rows(approval),
        "warnings": _review_warnings(approval),
        "otp": {
            "required": requirements["otp_required"],
            "sent": bool(approval.otp_hash),
            "delivery": (
                "console"
                if otp_delivery.uses_console_backend()
                else "external"
            ),
            "expires_at": approval.otp_expires_at,
        },
        "receipt": approval.result_data,
    }
