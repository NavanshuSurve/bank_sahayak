"""Helpers shared across the ``banking`` feature modules."""

from rest_framework import status
from rest_framework.response import Response


def error_response(detail, http_status, code, errors=None):
    return Response(
        {"code": code, "detail": detail, "errors": errors or {}},
        status=http_status,
    )


def get_linked_customer(request):
    """Return the banking customer linked to the authenticated user."""
    profile = getattr(request.user, "customer_profile", None)

    if profile is None:
        return None

    return profile.customer


def check_customer_access(request, customer_code):
    """
    Resolve the authenticated user's customer and reject access
    if the requested customer code belongs to someone else.
    """
    customer = get_linked_customer(request)

    if customer is None:
        return None, error_response(
            "No banking customer is linked to this login.",
            status.HTTP_403_FORBIDDEN,
            "PERMISSION_DENIED",
        )

    if customer.customer_code != customer_code:
        return None, error_response("Not found.", status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND")

    return customer, None
