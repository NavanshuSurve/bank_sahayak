from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, error_response, get_linked_customer
from ..operation_serializers import (
    TransactionDetailSerializer,
    TransactionFilterSerializer,
)
from .services import get_customer_transactions, get_transaction_by_reference
from .serializers import TransactionSerializer
from ..pagination import BankingPageNumberPagination
from drf_spectacular.utils import extend_schema
from ..api_contract_serializers import ErrorResponseSerializer, PaginatedTransactionResponseSerializer


@extend_schema(operation_id="customer_transactions", parameters=[TransactionFilterSerializer], responses={200: PaginatedTransactionResponseSerializer, 400: ErrorResponseSerializer}, tags=["Transactions"])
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

    paginator = BankingPageNumberPagination()
    page = paginator.paginate_queryset(transactions, request)
    serializer = TransactionSerializer(page, many=True)
    return paginator.get_paginated_response(serializer.data)


@extend_schema(operation_id="transaction_detail", responses={200: TransactionDetailSerializer, 404: ErrorResponseSerializer}, tags=["Transactions"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def transaction_detail(request, reference_number):
    """Read a single transaction; customers see only their own records."""
    customer = None
    if not request.user.is_staff:
        customer = get_linked_customer(request)
        if customer is None:
            return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    transaction = get_transaction_by_reference(
        reference_number, customer=customer
    )
    if transaction is None:
        return error_response("Not found.", status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND")

    return Response(TransactionDetailSerializer(transaction).data)
