from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, error_response, get_linked_customer
from ..idempotency import request_fingerprint, run_idempotent
from .services import get_loans
from .models import Loans
from .serializers import LoanCreateSerializer, LoanSerializer
from ..pagination import BankingPageNumberPagination
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from ..api_contract_serializers import ErrorResponseSerializer, PaginatedLoanResponseSerializer
from ..service_auth import require_internal_service_auth


@extend_schema(operation_id="customer_loans", responses={200: PaginatedLoanResponseSerializer, 403: ErrorResponseSerializer}, tags=["Loans"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_loans(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    loans = get_loans(customer)

    paginator = BankingPageNumberPagination()
    page = paginator.paginate_queryset(loans, request)
    return paginator.get_paginated_response(LoanSerializer(page, many=True).data)


@extend_schema(operation_id="loan_detail", responses={200: LoanSerializer, 404: ErrorResponseSerializer}, tags=["Loans"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def loan_detail(request, loan_id):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")
    loan = Loans.objects.filter(loan_id=loan_id, customer=customer).first()
    if loan is None:
        return error_response("Not found.", status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND")
    return Response(LoanSerializer(loan).data)


@extend_schema(operation_id="loan_create", request=LoanCreateSerializer, responses={201: LoanSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer, 409: ErrorResponseSerializer}, parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Loans"])
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def loan_create(request):
    """Create a loan request; the loan starts with status PENDING."""
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    serializer = LoanCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    effective = {
        "loan_type": serializer.validated_data["loan_type"],
        "principal_amount": serializer.validated_data["principal_amount"],
        "annual_interest_rate": serializer.validated_data["annual_interest_rate"],
        "tenure_months": serializer.validated_data["tenure_months"],
        "outstanding_amount": serializer.validated_data.get("outstanding_amount", serializer.validated_data["principal_amount"]),
    }
    fingerprint = request_fingerprint("loan_create", effective)

    def handler():
        loan = serializer.save(customer=customer)
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    return run_idempotent(request, "loan_create", fingerprint, handler)
