"""Read-only retrieval services for the loans feature."""

from .models import Loans


def get_loans(customer):
    """Return the customer's loans, most recent first."""
    return Loans.objects.filter(customer=customer).order_by("-created_at", "-loan_id")
