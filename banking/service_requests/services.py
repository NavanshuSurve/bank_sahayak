"""Read-only retrieval services for the service requests feature."""

from .models import ServiceRequests


def get_service_requests(customer):
    """Return the customer's service requests, most recent first."""
    return ServiceRequests.objects.filter(
        customer=customer
    ).order_by("-created_at", "-request_id")
