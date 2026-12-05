from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from rest_framework.response import Response

from .. import services
from ..common import check_customer_access, get_linked_customer
from ..idempotency import run_idempotent
from ..operation_serializers import (
    DepositRequestSerializer,
    OperationResultSerializer,
    TransferRequestSerializer,
    WithdrawalRequestSerializer,
)
from ..services import OperationError
from .services import get_customer_accounts, get_account_by_number
from .serializers import AccountSerializer


def _get_own_account(request, account_number):
    """
    Fetch an account by number, restricting it to the authenticated user's
    accounts and returning a (account, error) tuple.
    """
    customer = get_linked_customer(request)
    if customer is None:
        return None, Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    account = get_account_by_number(account_number, customer=customer)
    if account is None:
        return None, Response(
            {"detail": "Not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    return account, None


def _run_operation(request, operation, handler):
    """Apply common idempotency + business-error handling to mutations."""
    try:
        return run_idempotent(request, operation, handler)
    except OperationError as exc:
        return Response({"detail": exc.detail}, status=exc.status_code)


@extend_schema(responses=AccountSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_list(request):
    customer = get_linked_customer(request)

    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    accounts = get_customer_accounts(customer)

    serializer = AccountSerializer(accounts, many=True)
    return Response(serializer.data)


@extend_schema(responses=AccountSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def accounts_me(request):
    """Authenticated user's accounts."""
    return account_list(request)


@extend_schema(responses=AccountSerializer)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_detail(request, account_number):
    """Individual account details (the user's own accounts only)."""
    account, error = _get_own_account(request, account_number)
    if error:
        return error

    return Response(AccountSerializer(account).data)


@extend_schema(
    responses=inline_serializer(
        name="AccountBalance",
        fields={
            "account_number": serializers.CharField(),
            "balance": serializers.DecimalField(
                max_digits=14,
                decimal_places=2,
            ),
        },
    )
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def account_balance(request, account_number):
    """Current balance of the user's account."""
    account, error = _get_own_account(request, account_number)
    if error:
        return error

    return Response(
        {"account_number": account.account_number, "balance": account.balance}
    )


@extend_schema(responses=AccountSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_accounts(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    accounts = get_customer_accounts(customer)

    serializer = AccountSerializer(accounts, many=True)
    return Response(serializer.data)


@extend_schema(
    request=DepositRequestSerializer,
    responses={201: OperationResultSerializer},
)
@api_view(["POST"])
@permission_classes([IsAdminUser])
def account_deposit(request, account_number):
    """Admin-only deposit into any active account."""

    def handler():
        payload = DepositRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = services.deposit(
            account_number=account_number,
            amount=payload.validated_data["amount"],
            description=payload.validated_data.get("description") or "",
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "deposit", handler)


@extend_schema(
    request=WithdrawalRequestSerializer,
    responses={201: OperationResultSerializer},
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def account_withdraw(request, account_number):
    """Customer withdrawal from their own active account."""
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    def handler():
        payload = WithdrawalRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = services.withdraw(
            account_number=account_number,
            amount=payload.validated_data["amount"],
            description=payload.validated_data.get("description") or "",
            customer=customer,
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "withdrawal", handler)


@extend_schema(
    request=TransferRequestSerializer,
    responses={201: OperationResultSerializer},
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def account_transfer(request, account_number):
    """Customer transfer from their own account to any account number."""
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    def handler():
        payload = TransferRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = services.transfer(
            source_number=account_number,
            destination_number=payload.validated_data[
                "destination_account_number"
            ],
            amount=payload.validated_data["amount"],
            description=payload.validated_data.get("description") or "",
            customer=customer,
        )
        return Response(
            OperationResultSerializer(result).data,
            status=status.HTTP_201_CREATED,
        )

    return _run_operation(request, "transfer", handler)
