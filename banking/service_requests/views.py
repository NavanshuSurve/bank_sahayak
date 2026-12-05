from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, get_linked_customer
from .services import get_service_requests
from .serializers import ServiceRequestCreateSerializer, ServiceRequestSerializer


@extend_schema(responses=ServiceRequestSerializer(many=True))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_service_requests(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    service_requests = get_service_requests(customer)

    serializer = ServiceRequestSerializer(
        service_requests,
        many=True,
    )
    return Response(serializer.data)


@extend_schema(
    request=ServiceRequestCreateSerializer,
    responses={201: ServiceRequestSerializer},
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def service_request_create(request):
    """Create a service request for the authenticated user's customer."""
    customer = get_linked_customer(request)
    if customer is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    serializer = ServiceRequestCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    service_request = serializer.save(customer=customer)
    return Response(
        ServiceRequestSerializer(service_request).data,
        status=status.HTTP_201_CREATED,
    )
