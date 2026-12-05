"""Read-only retrieval services for the transactions feature."""

from .models import Transactions


def get_customer_transactions(
    customer,
    transaction_type=None,
    transaction_status=None,
    account_number=None,
    date_from=None,
    date_to=None,
    min_amount=None,
    max_amount=None,
):
    """Return the customer's transactions with the given filters applied."""
    queryset = (
        Transactions.objects.filter(account__customer=customer)
        .select_related("account")
        .order_by("-occurred_at", "-transaction_id")
    )

    if transaction_type:
        queryset = queryset.filter(
            transaction_type__iexact=transaction_type
        )
    if transaction_status:
        queryset = queryset.filter(
            transaction_status__iexact=transaction_status
        )
    if account_number:
        queryset = queryset.filter(
            account__account_number=account_number
        )
    if date_from:
        queryset = queryset.filter(occurred_at__gte=date_from)
    if date_to:
        queryset = queryset.filter(occurred_at__lte=date_to)
    if min_amount is not None:
        queryset = queryset.filter(amount__gte=min_amount)
    if max_amount is not None:
        queryset = queryset.filter(amount__lte=max_amount)

    return queryset


def get_transaction_by_reference(reference_number, customer=None):
    """
    Return the transaction with ``reference_number`` or None.

    When ``customer`` is given, transactions belonging to other
    customers are not visible.
    """
    queryset = Transactions.objects.filter(
        reference_number=reference_number
    ).select_related("account", "account__customer")
    if customer is not None:
        queryset = queryset.filter(account__customer=customer)
    return queryset.first()
