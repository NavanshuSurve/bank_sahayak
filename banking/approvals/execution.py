"""Dispatches an approved operation to the banking business services.

Execution deliberately reuses the same service functions as the public write
APIs, so an approved operation goes through the identical balance checks,
row locks and transaction writes.
"""

import json
from decimal import Decimal

from rest_framework.utils.encoders import JSONEncoder

from banking import services as banking_services
from banking.cards.serializers import BankCardSerializer
from banking.cards.services import block_card, unblock_card
from banking.loans.serializers import LoanCreateSerializer, LoanSerializer
from banking.operation_serializers import OperationResultSerializer
from banking.service_requests.serializers import (
    ServiceRequestCreateSerializer,
    ServiceRequestSerializer,
)

from .exceptions import ApprovalExecutionFailed


def _json_safe(value):
    return json.loads(json.dumps(value, cls=JSONEncoder))


def _transfer(payload, customer):
    result = banking_services.transfer(
        source_number=payload["from_account_number"],
        destination_number=payload["destination_account_number"],
        amount=Decimal(str(payload["amount"])),
        description=payload.get("description") or "",
        customer=customer,
    )
    return 201, OperationResultSerializer(result).data


def _withdrawal(payload, customer):
    result = banking_services.withdraw(
        account_number=payload["account_number"],
        amount=Decimal(str(payload["amount"])),
        description=payload.get("description") or "",
        customer=customer,
    )
    return 201, OperationResultSerializer(result).data


def _card_block(payload, customer):
    card = block_card(
        payload["card_id"],
        customer,
        payload["reason"],
    )
    return 200, BankCardSerializer(card).data


def _card_unblock(payload, customer):
    card = unblock_card(
        payload["card_id"],
        customer,
    )
    return 200, BankCardSerializer(card).data


def _loan_create(payload, customer):
    serializer = LoanCreateSerializer(data=payload)
    serializer.is_valid(raise_exception=True)
    loan = serializer.save(customer=customer)
    return 201, LoanSerializer(loan).data


def _service_request_create(payload, customer):
    serializer = ServiceRequestCreateSerializer(data=payload)
    serializer.is_valid(raise_exception=True)
    service_request = serializer.save(customer=customer)
    return 201, ServiceRequestSerializer(service_request).data


OPERATION_HANDLERS = {
    "transfer": _transfer,
    "withdrawal": _withdrawal,
    "card_block": _card_block,
    "card_unblock": _card_unblock,
    "loan_create": _loan_create,
    "service_request_create": _service_request_create,
}


def execute_operation(approval):
    """Run the approved operation and return ``(http_status, receipt)``."""
    handler = OPERATION_HANDLERS.get(approval.operation)
    if handler is None:
        raise ApprovalExecutionFailed("Unsupported operation.")

    status_code, data = handler(approval.payload, approval.customer)
    return status_code, _json_safe(data)
