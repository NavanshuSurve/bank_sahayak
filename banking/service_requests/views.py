from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..common import check_customer_access, error_response, get_linked_customer
from ..idempotency import request_fingerprint, run_idempotent
from .services import get_service_requests
from .models import ServiceRequests
from .serializers import ServiceRequestCreateSerializer, ServiceRequestSerializer
from ..pagination import BankingPageNumberPagination
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from ..api_contract_serializers import ErrorResponseSerializer, PaginatedServiceRequestResponseSerializer
from ..service_auth import require_internal_service_auth


@extend_schema(operation_id="customer_service_requests", responses={200: PaginatedServiceRequestResponseSerializer, 403: ErrorResponseSerializer}, tags=["Service Requests"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def customer_service_requests(request, customer_code):
    customer, error = check_customer_access(request, customer_code)
    if error:
        return error

    service_requests = get_service_requests(customer)

    paginator = BankingPageNumberPagination()
    page = paginator.paginate_queryset(service_requests, request)
    return paginator.get_paginated_response(ServiceRequestSerializer(page, many=True).data)


@extend_schema(operation_id="service_request_detail", responses={200: ServiceRequestSerializer, 404: ErrorResponseSerializer}, tags=["Service Requests"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def service_request_detail(request, ticket_number):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")
    service_request = ServiceRequests.objects.filter(ticket_number=ticket_number, customer=customer).first()
    if service_request is None:
        return error_response("Not found.", status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND")
    return Response(ServiceRequestSerializer(service_request).data)


@extend_schema(operation_id="service_request_create", request=ServiceRequestCreateSerializer, responses={201: ServiceRequestSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer, 409: ErrorResponseSerializer}, parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Service Requests"])
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def service_request_create(request):
    """Create a service request for the authenticated user's customer."""
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    serializer = ServiceRequestCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    effective = {
        "category": serializer.validated_data["category"],
        "description": serializer.validated_data["description"],
        "priority": serializer.validated_data["priority"],
    }
    fingerprint = request_fingerprint("service_request_create", effective)

    def handler():
        service_request = serializer.save(customer=customer)
        return Response(ServiceRequestSerializer(service_request).data, status=status.HTTP_201_CREATED)

    return run_idempotent(request, "service_request_create", fingerprint, handler)
