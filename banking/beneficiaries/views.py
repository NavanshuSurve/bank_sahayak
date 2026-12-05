from uuid import UUID

from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema

from banking.api_contract_serializers import ErrorResponseSerializer, PaginatedBeneficiaryResponseSerializer
from banking.common import error_response, get_linked_customer
from banking.models import Beneficiary
from banking.pagination import BankingPageNumberPagination
from banking.service_auth import require_internal_service_auth

from .serializers import BeneficiaryResolutionSerializer, BeneficiarySearchSerializer, BeneficiarySerializer


def _owned_beneficiary(beneficiary_id, customer):
    try:
        beneficiary_id = UUID(str(beneficiary_id))
    except (TypeError, ValueError):
        return None
    return Beneficiary.objects.select_related("destination_account").filter(
        beneficiary_id=beneficiary_id, owner_customer=customer
    ).first()


@extend_schema(operation_id="list_beneficiaries", parameters=[BeneficiarySearchSerializer], responses=PaginatedBeneficiaryResponseSerializer, tags=["Beneficiaries"])
@api_view(["GET"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def beneficiary_list(request):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    query = BeneficiarySearchSerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    search = query.validated_data.get("search")
    queryset = Beneficiary.objects.select_related("destination_account").filter(owner_customer=customer)
    if search:
        queryset = queryset.filter(display_name__icontains=search) | queryset.filter(owner_customer=customer, nickname__icontains=search)
    queryset = queryset.order_by("display_name", "created_at", "beneficiary_id")
    paginator = BankingPageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    return paginator.get_paginated_response(BeneficiarySerializer(page, many=True).data)


@extend_schema(operation_id="get_beneficiary_details", responses={200: BeneficiarySerializer, 404: ErrorResponseSerializer}, tags=["Beneficiaries"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def beneficiary_detail(request, beneficiary_id):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    beneficiary = _owned_beneficiary(beneficiary_id, customer)
    if beneficiary is None:
        return error_response("Not found.", 404, "RESOURCE_NOT_FOUND")
    return Response(BeneficiarySerializer(beneficiary).data)


@extend_schema(operation_id="resolve_beneficiary", responses={200: BeneficiaryResolutionSerializer, 403: ErrorResponseSerializer, 404: ErrorResponseSerializer}, parameters=[OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)], tags=["Beneficiaries"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def beneficiary_resolve(request, beneficiary_id):
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    beneficiary = _owned_beneficiary(beneficiary_id, customer)
    if beneficiary is None:
        return error_response("Not found.", 404, "RESOURCE_NOT_FOUND")
    usable = beneficiary.status == Beneficiary.Status.ACTIVE and beneficiary.destination_account.account_status == "ACTIVE"
    reason = None if usable else ("BENEFICIARY_INACTIVE" if beneficiary.status != Beneficiary.Status.ACTIVE else "DESTINATION_ACCOUNT_INACTIVE")
    data = {
        "beneficiary_id": beneficiary.beneficiary_id,
        "destination_account_number": beneficiary.destination_account.account_number if usable else None,
        "currency": beneficiary.destination_account.currency if usable else None,
        "usable": usable,
        "reason": reason,
    }
    response = Response(BeneficiaryResolutionSerializer(data).data)
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return response
