"""Write tools exposed to the AI.

These tools never move money or change state themselves: each one validates
its arguments, asks the approval service for a pending human approval and
returns only the approval identifier. The customer authorizes the operation
in the isolated approval window, and the LLM later phrases the stored
receipt. No password, OTP or full account number is ever returned here.
"""

from decimal import Decimal

from rest_framework import serializers

from ai.exceptions import ToolInputError
from banking.approvals.exceptions import ApprovalError
from banking.approvals.services import create_approval
from banking.models import CARD_REASONS, BankCard


def _pending_approval(approval):
    return {
        "status": "pending_approval",
        "approval_id": str(approval.approval_id),
        "operation": approval.operation,
        "risk_tier": approval.risk_tier,
        "expires_at": approval.expires_at.isoformat(),
        "message": (
            "Approval created and waiting for the customer. Tell the "
            "customer the request is ready and must be confirmed in the "
            "approval window. Do NOT say you cannot perform the operation."
        ),
    }


def _create(customer, operation, payload):
    try:
        approval = create_approval(
            customer=customer,
            operation=operation,
            payload=payload,
        )
    except ApprovalError as exc:
        raise ToolInputError(exc.detail)

    return _pending_approval(approval)


# Transfer -----------------------------------------------------------------

TRANSFER_MONEY_DEFINITION = {
    "type": "function",
    "function": {
        "name": "transfer_money",
        "description": (
            "Prepare a money transfer from the customer's account. This does "
            "NOT execute the transfer: it creates an approval request the "
            "customer must confirm in the approval window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "from_account_number": {
                    "type": "string",
                    "description": "The customer's source account number.",
                },
                "destination_account_number": {
                    "type": "string",
                    "description": "Destination account number.",
                },
                "amount": {
                    "type": "number",
                    "description": "Amount to transfer, greater than zero.",
                },
                "description": {
                    "type": "string",
                    "description": "Optional transfer note.",
                },
            },
            "required": [
                "from_account_number",
                "destination_account_number",
                "amount",
            ],
            "additionalProperties": False,
        },
    },
}


class TransferMoneyArguments(serializers.Serializer):
    from_account_number = serializers.CharField(max_length=24)
    destination_account_number = serializers.CharField(max_length=24)
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=250,
    )


def transfer_money(
    customer,
    from_account_number,
    destination_account_number,
    amount,
    description=None,
):
    return _create(
        customer,
        "transfer",
        {
            "from_account_number": from_account_number,
            "destination_account_number": destination_account_number,
            "amount": amount,
            "description": description or "",
        },
    )


# Withdrawal ---------------------------------------------------------------

WITHDRAW_MONEY_DEFINITION = {
    "type": "function",
    "function": {
        "name": "withdraw_money",
        "description": (
            "Prepare a cash withdrawal from the customer's account. This "
            "does NOT execute the withdrawal: it creates an approval request "
            "the customer must confirm in the approval window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "account_number": {
                    "type": "string",
                    "description": "The customer's account number.",
                },
                "amount": {
                    "type": "number",
                    "description": "Amount to withdraw, greater than zero.",
                },
                "description": {
                    "type": "string",
                    "description": "Optional withdrawal note.",
                },
            },
            "required": ["account_number", "amount"],
            "additionalProperties": False,
        },
    },
}


class WithdrawMoneyArguments(serializers.Serializer):
    account_number = serializers.CharField(max_length=24)
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=250,
    )


def withdraw_money(customer, account_number, amount, description=None):
    return _create(
        customer,
        "withdrawal",
        {
            "account_number": account_number,
            "amount": amount,
            "description": description or "",
        },
    )


# Cards --------------------------------------------------------------------

def _match_card(customer, card_last_four, card_label=None):
    cards = BankCard.objects.filter(account__customer=customer)
    if card_label:
        cards = cards.filter(card_label__iexact=card_label)

    matches = list(
        cards.filter(card_last_four=card_last_four)
        .order_by("card_label")[:2]
    )
    if not matches:
        # The customer may have referenced a label fragment ("card 0003")
        # instead of the last four digits.
        matches = list(
            cards.filter(card_label__icontains=card_last_four)
            .order_by("card_label")[:2]
        )

    if not matches:
        raise ToolInputError(
            "No matching card was found. Use get_cards to list the "
            "customer's cards."
        )
    if len(matches) > 1:
        raise ToolInputError(
            "Multiple cards match; ask the customer for the card label."
        )

    return matches[0]


BLOCK_CARD_DEFINITION = {
    "type": "function",
    "function": {
        "name": "block_card",
        "description": (
            "Prepare a request to block one of the customer's cards. This "
            "does NOT block the card: it creates an approval request the "
            "customer must confirm in the approval window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_last_four": {
                    "type": "string",
                    "description": "Last four digits of the card.",
                },
                "reason": {
                    "type": "string",
                    "enum": list(CARD_REASONS),
                    "description": "Why the card should be blocked.",
                },
                "card_label": {
                    "type": "string",
                    "description": (
                        "Optional card label, used when several cards share "
                        "the same last four digits."
                    ),
                },
            },
            "required": ["card_last_four", "reason"],
            "additionalProperties": False,
        },
    },
}


class BlockCardArguments(serializers.Serializer):
    card_last_four = serializers.RegexField(r"^[0-9]{4}$")
    reason = serializers.ChoiceField(choices=CARD_REASONS)
    card_label = serializers.CharField(
        required=False,
        allow_blank=False,
        max_length=80,
    )


def block_card(customer, card_last_four, reason, card_label=None):
    card = _match_card(customer, card_last_four, card_label)
    if card.status == BankCard.Status.BLOCKED:
        raise ToolInputError(
            f"Card {card.card_label} XXXX{card.card_last_four} is already "
            "blocked. Do not retry block_card. Tell the customer it is "
            "already blocked and offer to unblock it instead."
        )
    return _create(
        customer,
        "card_block",
        {
            "card_id": str(card.card_id),
            "card_label": card.card_label,
            "card_last_four": card.card_last_four,
            "reason": reason,
        },
    )


UNBLOCK_CARD_DEFINITION = {
    "type": "function",
    "function": {
        "name": "unblock_card",
        "description": (
            "Prepare a request to unblock one of the customer's cards. This "
            "does NOT unblock the card: it creates an approval request the "
            "customer must confirm in the approval window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "card_last_four": {
                    "type": "string",
                    "description": "Last four digits of the card.",
                },
                "card_label": {
                    "type": "string",
                    "description": (
                        "Optional card label, used when several cards share "
                        "the same last four digits."
                    ),
                },
            },
            "required": ["card_last_four"],
            "additionalProperties": False,
        },
    },
}


class UnblockCardArguments(serializers.Serializer):
    card_last_four = serializers.RegexField(r"^[0-9]{4}$")
    card_label = serializers.CharField(
        required=False,
        allow_blank=False,
        max_length=80,
    )


def unblock_card(customer, card_last_four, card_label=None):
    card = _match_card(customer, card_last_four, card_label)
    if card.status != BankCard.Status.BLOCKED:
        raise ToolInputError(
            f"Card {card.card_label} XXXX{card.card_last_four} is not "
            "blocked. Do not retry unblock_card. Tell the customer it is "
            "already active."
        )
    return _create(
        customer,
        "card_unblock",
        {
            "card_id": str(card.card_id),
            "card_label": card.card_label,
            "card_last_four": card.card_last_four,
            "previous_block_reason": card.block_reason,
        },
    )


# Loan request -------------------------------------------------------------

CREATE_LOAN_REQUEST_DEFINITION = {
    "type": "function",
    "function": {
        "name": "create_loan_request",
        "description": (
            "Prepare a loan application for the customer. This does NOT "
            "create the loan: it creates an approval request the customer "
            "must confirm in the approval window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "loan_type": {
                    "type": "string",
                    "description": "Loan product, e.g. PERSONAL or HOME.",
                },
                "principal_amount": {
                    "type": "number",
                    "description": "Requested principal amount.",
                },
                "annual_interest_rate": {
                    "type": "number",
                    "description": "Annual interest rate percentage.",
                },
                "tenure_months": {
                    "type": "integer",
                    "description": "Loan tenure in months.",
                },
            },
            "required": [
                "loan_type",
                "principal_amount",
                "annual_interest_rate",
                "tenure_months",
            ],
            "additionalProperties": False,
        },
    },
}


class CreateLoanRequestArguments(serializers.Serializer):
    loan_type = serializers.CharField(max_length=30)
    principal_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    annual_interest_rate = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    tenure_months = serializers.IntegerField(min_value=1)


def create_loan_request(
    customer,
    loan_type,
    principal_amount,
    annual_interest_rate,
    tenure_months,
):
    return _create(
        customer,
        "loan_create",
        {
            "loan_type": loan_type,
            "principal_amount": principal_amount,
            "annual_interest_rate": annual_interest_rate,
            "tenure_months": tenure_months,
        },
    )


# Service request ----------------------------------------------------------

CREATE_SERVICE_REQUEST_DEFINITION = {
    "type": "function",
    "function": {
        "name": "create_service_request",
        "description": (
            "Prepare a bank service request (support ticket) for the "
            "customer. This does NOT create the ticket: it creates an "
            "approval request the customer must confirm in the approval "
            "window."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Request category.",
                },
                "description": {
                    "type": "string",
                    "description": "What the customer needs help with.",
                },
                "priority": {
                    "type": "string",
                    "description": "Priority, e.g. LOW, MEDIUM or HIGH.",
                },
            },
            "required": ["category", "description", "priority"],
            "additionalProperties": False,
        },
    },
}


class CreateServiceRequestArguments(serializers.Serializer):
    category = serializers.CharField(max_length=40)
    description = serializers.CharField(max_length=2000)
    priority = serializers.CharField(max_length=10)


def create_service_request(customer, category, description, priority):
    return _create(
        customer,
        "service_request_create",
        {
            "category": category,
            "description": description,
            "priority": priority,
        },
    )
