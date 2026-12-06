"""Turns an authoritative approval receipt into a customer-facing reply.

The model only ever sees the stored result of an operation that already ran;
it cannot change balances, statuses or the receipt itself.
"""

import json

from banking.approvals.models import ApprovalRequest
from banking.approvals.exceptions import ApprovalError
from banking.approvals.services import get_approval

from .exceptions import AIServiceError
from .services import generate_response


TERMINAL_STATUSES = {
    ApprovalRequest.Status.DENIED,
    ApprovalRequest.Status.EXPIRED,
    ApprovalRequest.Status.EXECUTED,
    ApprovalRequest.Status.FAILED,
}

SYSTEM_PROMPT = (
    "You are Bank Sahayak, a banking assistant. The user message contains "
    "the authoritative stored result of an operation the customer approved. "
    "Write 1-3 short, friendly sentences for the customer. Use only the "
    "provided facts: never invent amounts, balances or reference numbers. "
    "If the operation failed, say so plainly. Never mention passwords, OTPs, "
    "internal codes or the approval workflow itself."
)


def _fallback(approval):
    if approval.status == ApprovalRequest.Status.EXECUTED:
        receipt = approval.result_data or {}
        message = receipt.get("message") or "The operation completed successfully."
        transactions = receipt.get("transactions") or []
        reference = ""
        if transactions and transactions[0].get("reference_number"):
            reference = (
                f" Reference: {transactions[0]['reference_number']}."
            )
        return f"{message}{reference}"

    if approval.status == ApprovalRequest.Status.FAILED:
        error = (approval.result_data or {}).get("error")
        return (
            f"The operation could not be completed: {error}"
            if error
            else "The operation could not be completed."
        )

    if approval.status == ApprovalRequest.Status.DENIED:
        return "The operation was cancelled and nothing was executed."

    if approval.status == ApprovalRequest.Status.EXPIRED:
        return "The approval request expired and nothing was executed."

    return "The approval is still pending."


def _facts(approval):
    return json.dumps(
        {
            "operation": approval.operation,
            "status": approval.status,
            "receipt": approval.result_data,
        },
        default=str,
        ensure_ascii=False,
    )


def summarize_approval(approval_id, *, customer, user, language=None):
    approval = get_approval(
        approval_id,
        customer=customer,
        user=user,
    )
    if approval.status not in TERMINAL_STATUSES:
        raise ApprovalError(
            "The approval is still pending.",
            code="APPROVAL_PENDING",
            status_code=409,
        )

    fallback = _fallback(approval)

    language_instruction = (
        f" Reply in {language}." if language else ""
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "Authoritative result:\n"
                f"{_facts(approval)}\n\n"
                f"Summarize this result for the customer.{language_instruction}"
            ),
        },
    ]

    reply = ""
    try:
        response = generate_response(messages=messages)
        if response.choices:
            reply = (response.choices[0].message.content or "").strip()
    except AIServiceError:
        reply = ""

    return {
        "approval_id": str(approval.approval_id),
        "status": approval.status,
        "reply": reply or fallback,
        "receipt": approval.result_data,
    }
