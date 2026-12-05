from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, get_linked_customer
from ..operation_serializers import (
    TransactionDetailSerializer,
    TransactionFilterSerializer,
)
from .services import get_customer_transactions, get_transaction_by_reference
from .serializers import TransactionSerializer


@extend_schema(responses=TransactionSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_transactions(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    filters = TransactionFilterSerializer(data=request.query_params)
    filters.is_valid(raise_exception=True)
    values = filters.validated_data

    transactions = get_customer_transactions(customer, **values)

    serializer = TransactionSerializer(transactions, many=True)
    return Response(serializer.data)


@extend_schema(responses=TransactionDetailSerializer)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def transaction_detail(request, reference_number):
    """Read a single transaction; customers see only their own records."""
    customer = None
    if not request.user.is_staff:
        customer = get_linked_customer(request)
        if customer is None:
            return Response(
                {"detail": "No banking customer is linked to this login."},
                status=status.HTTP_403_FORBIDDEN,
            )

    transaction = get_transaction_by_reference(
        reference_number, customer=customer
    )
    if transaction is None:
        return Response(
            {"detail": "Not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    return Response(TransactionDetailSerializer(transaction).data)
