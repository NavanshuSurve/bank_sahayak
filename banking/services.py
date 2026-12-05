"""Business logic for money movement operations.

All functions in this module are atomic and lock the affected account rows so
that concurrent operations cannot produce lost updates. They raise
``OperationError`` subclasses for expected business failures; views translate
those into HTTP responses.
"""

import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .accounts.models import Accounts
from .transactions.models import Transactions

ACTIVE_STATUS = "ACTIVE"

TXN_DEPOSIT = "DEPOSIT"
TXN_WITHDRAWAL = "WITHDRAWAL"
TXN_TRANSFER_OUT = "TRANSFER_OUT"
TXN_TRANSFER_IN = "TRANSFER_IN"
TXN_STATUS_SUCCESS = "SUCCESS"


class OperationError(Exception):
    """Base class for expected money-movement failures."""

    status_code = 400

    def __init__(self, detail, status_code=None):
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code

    @property
    def code(self):
        return {
            "InsufficientFunds": "INSUFFICIENT_FUNDS",
            "AccountInactive": "ACCOUNT_INACTIVE",
            "CurrencyMismatch": "CURRENCY_MISMATCH",
            "AccountNotFound": "RESOURCE_NOT_FOUND",
            "CardAlreadyBlocked": "CARD_ALREADY_BLOCKED",
        }.get(self.__class__.__name__, "BUSINESS_RULE_VIOLATION")


class AccountNotFound(OperationError):
    status_code = 404


class AccountInactive(OperationError):
    status_code = 409


class InsufficientFunds(OperationError):
    status_code = 400


class CurrencyMismatch(OperationError):
    status_code = 400


class SameAccountTransfer(OperationError):
    status_code = 400


def _validate_amount(amount):
    if isinstance(amount, bool) or amount is None:
        raise OperationError("A valid amount is required.")
    try:
        value = amount if isinstance(amount, Decimal) else Decimal(str(amount))
    except (ValueError, TypeError, ArithmeticError):
        raise OperationError("A valid amount is required.")
    if not value.is_finite() or value <= Decimal("0"):
        raise OperationError("Amount must be greater than zero.")
    return value.quantize(Decimal("0.01"))


def _get_account(account_number, customer=None, lock=False):
    """Fetch an account, optionally restricted to a customer and/or locked."""
    queryset = Accounts.objects.filter(account_number=account_number)
    if customer is not None:
        queryset = queryset.filter(customer=customer)
    if lock:
        queryset = queryset.select_for_update()
    account = queryset.select_related("customer").first()
    if account is None:
        raise AccountNotFound("Account not found.")
    return account


def _ensure_active(account, label="Account"):
    if str(account.account_status).upper() != ACTIVE_STATUS:
        raise AccountInactive(f"{label} is not active.")


def _new_reference(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:16].upper()}"


def _create_transaction(account, reference, txn_type, amount, description):
    return Transactions.objects.create(
        transaction_id=uuid.uuid4(),
        reference_number=reference,
        account=account,
        transaction_type=txn_type,
        amount=amount,
        description=(description or "")[:250],
        transaction_status=TXN_STATUS_SUCCESS,
        occurred_at=timezone.now(),
    )


@transaction.atomic
def deposit(account_number, amount, description="", customer=None):
    """Credit an account. ``customer`` is None for admin-initiated deposits."""
    amount = _validate_amount(amount)
    account = _get_account(account_number, customer=customer, lock=True)
    _ensure_active(account)

    account.balance += amount
    account.save(update_fields=["balance"])

    txn = _create_transaction(
        account,
        _new_reference("DEP"),
        TXN_DEPOSIT,
        amount,
        description or "Cash deposit",
    )
    return {
        "message": "Deposit completed.",
        "account_number": account.account_number,
        "balance": account.balance,
        "transactions": [txn],
    }


@transaction.atomic
def withdraw(account_number, amount, description="", customer=None):
    """Debit the customer's own account after checking available funds."""
    amount = _validate_amount(amount)
    account = _get_account(account_number, customer=customer, lock=True)
    _ensure_active(account)

    if account.balance < amount:
        raise InsufficientFunds("Insufficient funds.")

    account.balance -= amount
    account.save(update_fields=["balance"])

    txn = _create_transaction(
        account,
        _new_reference("WDL"),
        TXN_WITHDRAWAL,
        amount,
        description or "Cash withdrawal",
    )
    return {
        "message": "Withdrawal completed.",
        "account_number": account.account_number,
        "balance": account.balance,
        "transactions": [txn],
    }


@transaction.atomic
def transfer(source_number, destination_number, amount, description="", customer=None):
    """Move funds between any two accounts, writing two linked transactions."""
    amount = _validate_amount(amount)

    if source_number == destination_number:
        raise SameAccountTransfer("Source and destination accounts must be different.")

    # Resolve both accounts first, then lock them in a stable order to avoid
    # deadlocks when two transfers touch the same pair of accounts.
    source = _get_account(source_number, customer=customer)
    destination = _get_account(destination_number)

    first, second = sorted((source, destination), key=lambda item: str(item.pk))
    first = Accounts.objects.select_for_update().get(pk=first.pk)
    second = Accounts.objects.select_for_update().get(pk=second.pk)

    if first.pk == source.pk:
        source, destination = first, second
    else:
        source, destination = second, first

    _ensure_active(source, "Source account")
    _ensure_active(destination, "Destination account")

    if source.currency != destination.currency:
        raise CurrencyMismatch("Source and destination currencies must match.")

    if source.balance < amount:
        raise InsufficientFunds("Insufficient funds.")

    base_reference = _new_reference("TRF")

    source.balance -= amount
    source.save(update_fields=["balance"])
    destination.balance += amount
    destination.save(update_fields=["balance"])

    outgoing = _create_transaction(
        source,
        f"{base_reference}-OUT",
        TXN_TRANSFER_OUT,
        amount,
        description or f"Transfer to {destination.account_number}",
    )
    incoming = _create_transaction(
        destination,
        f"{base_reference}-IN",
        TXN_TRANSFER_IN,
        amount,
        description or f"Transfer from {source.account_number}",
    )
    return {
        "message": "Transfer completed.",
        "account_number": source.account_number,
        "balance": source.balance,
        "transactions": [outgoing, incoming],
        "destination_account_number": destination.account_number,
        "destination_balance": destination.balance,
    }
