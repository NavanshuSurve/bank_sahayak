from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, get_linked_customer
from .services import get_loans
from .serializers import LoanCreateSerializer, LoanSerializer


@extend_schema(responses=LoanSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_loans(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    loans = get_loans(customer)

    serializer = LoanSerializer(loans, many=True)
    return Response(serializer.data)


@extend_schema(
    request=LoanCreateSerializer,
    responses={201: LoanSerializer},
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def loan_create(request):
    """Create a loan request; the loan starts with status PENDING."""
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = LoanCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    loan = serializer.save(customer=customer)
    return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)
