from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response

from .. import services
from ..common import check_customer_access, error_response, get_linked_customer
from ..idempotency import request_fingerprint, run_idempotent
from ..operation_serializers import (
    DepositRequestSerializer,
    OperationResultSerializer,
    BalanceResponseSerializer,
    TransferRequestSerializer,
    WithdrawalRequestSerializer,
)
from ..services import OperationError
from .services import get_customer_accounts, get_account_by_number
from .serializers import AccountSerializer
from ..throttles import FinancialMutationThrottle
from ..service_auth import require_internal_service_auth
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from drf_spectacular.types import OpenApiTypes
from ..api_contract_serializers import ErrorResponseSerializer


def _get_own_account(request, account_number):
    """
    Fetch an account by number, restricting it to the authenticated user's
    accounts and returning a (account, error) tuple.
    """
    customer = get_linked_customer(request)
    if customer is None:
        return None, error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    account = get_account_by_number(account_number, customer=customer)
    if account is None:
        return None, error_response("Not found.", status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND")

    return account, None


def _run_operation(request, operation, fingerprint, handler):
    """Apply common idempotency + business-error handling to mutations."""
    try:
        return run_idempotent(request, operation, fingerprint, handler)
    except OperationError as exc:
        return error_response(exc.detail, exc.status_code, exc.code)


def _account_list_response(request):
    customer = get_linked_customer(request)

    if customer is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    accounts = get_customer_accounts(customer)

    serializer = AccountSerializer(accounts, many=True)
    return Response(serializer.data)


@extend_schema(operation_id="account_list", responses=AccountSerializer(many=True), tags=["Accounts"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_list(request):
    return _account_list_response(request)


@extend_schema(operation_id="accounts_me", responses=AccountSerializer(many=True), tags=["Accounts"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def accounts_me(request):
    """Authenticated user's accounts."""
    return _account_list_response(request)


@extend_schema(operation_id="account_detail", responses={200: AccountSerializer, 404: ErrorResponseSerializer}, tags=["Accounts"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_detail(request, account_number):
    """Individual account details (the user's own accounts only)."""
    account, error = _get_own_account(request, account_number)
    if error:
        return error

    return Response(AccountSerializer(account).data)


@extend_schema(operation_id="account_balance", responses={200: BalanceResponseSerializer, 404: ErrorResponseSerializer}, tags=["Accounts"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_balance(request, account_number):
    """Current balance of the user's account."""
    account, error = _get_own_account(request, account_number)
    if error:
        return error

    return Response(BalanceResponseSerializer({
        "account_number": account.account_number,
        "balance": account.balance,
    }).data)


@extend_schema(operation_id="customer_accounts", responses=AccountSerializer(many=True), tags=["Accounts"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_accounts(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    accounts = get_customer_accounts(customer)

    serializer = AccountSerializer(accounts, many=True)
    return Response(serializer.data)


@extend_schema(operation_id="account_deposit", request=DepositRequestSerializer, responses={201: OperationResultSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer, 409: ErrorResponseSerializer}, parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Accounts"])
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAdminUser])
@throttle_classes([FinancialMutationThrottle])
def account_deposit(request, account_number):
    """Admin-only deposit into any active account."""
    payload = DepositRequestSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    amount = payload.validated_data["amount"]
    description = payload.validated_data.get("description") or "Cash deposit"

    def handler():
        result = services.deposit(
            account_number=account_number,
            amount=amount,
            description=description,
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "deposit", request_fingerprint("deposit", {
        "account_number": account_number,
        "amount": amount,
        "description": description,
    }), handler)


@extend_schema(operation_id="account_withdraw", request=WithdrawalRequestSerializer, responses={201: OperationResultSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer, 409: ErrorResponseSerializer}, parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Accounts"])
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([FinancialMutationThrottle])
def account_withdraw(request, account_number):
    """Customer withdrawal from their own active account."""
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )
    payload = WithdrawalRequestSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    amount = payload.validated_data["amount"]
    description = payload.validated_data.get("description") or "Cash withdrawal"

    def handler():
        result = services.withdraw(
            account_number=account_number,
            amount=amount,
            description=description,
            customer=customer,
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "withdrawal", request_fingerprint("withdrawal", {
        "account_number": account_number,
        "amount": amount,
        "description": description,
    }), handler)


@extend_schema(operation_id="account_transfer", request=TransferRequestSerializer, responses={201: OperationResultSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer, 409: ErrorResponseSerializer}, parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Accounts"])
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([FinancialMutationThrottle])
def account_transfer(request, account_number):
    """Customer transfer from their own account to any account number."""
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )
    payload = TransferRequestSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    amount = payload.validated_data["amount"]
    destination = payload.validated_data["destination_account_number"]
    description = payload.validated_data.get("description") or f"Transfer to {destination}"

    def handler():
        result = services.transfer(
            source_number=account_number,
            destination_number=destination,
            amount=amount,
            description=description,
            customer=customer,
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "transfer", request_fingerprint("transfer", {
        "source_account_number": account_number,
        "destination_account_number": destination,
        "amount": amount,
        "description": description,
    }), handler)
