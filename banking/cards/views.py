from uuid import UUID

from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema

from banking.api_contract_serializers import ErrorResponseSerializer, PaginatedCardResponseSerializer
from banking.common import error_response, get_linked_customer
from banking.idempotency import request_fingerprint, run_idempotent
from banking.models import BankCard
from banking.pagination import BankingPageNumberPagination
from banking.services import OperationError
from banking.throttles import FinancialMutationThrottle
from banking.service_auth import require_internal_service_auth

from .serializers import BankCardSerializer, CardBlockSerializer
from .services import block_card, unblock_card


def _owned_card(card_id, customer):
    try:
        card_id = UUID(str(card_id))
    except (TypeError, ValueError):
        return None
    return BankCard.objects.select_related("account").filter(
        card_id=card_id, account__customer=customer
    ).first()


@extend_schema(operation_id="list_cards", responses=PaginatedCardResponseSerializer, tags=["Cards"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def card_list(request):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    queryset = BankCard.objects.select_related("account").filter(account__customer=customer).order_by("card_label", "card_id")
    paginator = BankingPageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    return paginator.get_paginated_response(BankCardSerializer(page, many=True).data)


@extend_schema(operation_id="get_card_details", responses={200: BankCardSerializer, 404: ErrorResponseSerializer}, tags=["Cards"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def card_detail(request, card_id):
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    card = _owned_card(card_id, customer)
    if card is None:
        return error_response("Not found.", 404, "RESOURCE_NOT_FOUND")
    return Response(BankCardSerializer(card).data)


@extend_schema(
    operation_id="block_card",
    request=CardBlockSerializer,
    responses={200: BankCardSerializer, 400: ErrorResponseSerializer, 404: ErrorResponseSerializer, 409: ErrorResponseSerializer},
    parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)],
    tags=["Cards"],
)
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([FinancialMutationThrottle])
def card_block(request, card_id):
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    card = _owned_card(card_id, customer)
    if card is None:
        return error_response("Not found.", 404, "RESOURCE_NOT_FOUND")
    payload = CardBlockSerializer(data=request.data)
    payload.is_valid(raise_exception=True)
    reason = payload.validated_data["reason"]
    fingerprint = request_fingerprint("card_block", {"card_id": str(card_id), "reason": reason})

    def handler():
        return Response(BankCardSerializer(block_card(card_id, customer, reason)).data, status=status.HTTP_200_OK)

    try:
        return run_idempotent(request, "card_block", fingerprint, handler)
    except OperationError as exc:
        return error_response(exc.detail, exc.status_code, exc.code)


@extend_schema(
    operation_id="unblock_card",
    request=None,
    responses={200: BankCardSerializer, 400: ErrorResponseSerializer, 404: ErrorResponseSerializer, 409: ErrorResponseSerializer},
    parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True), OpenApiParameter("X-BankSahayak-Service-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)],
    tags=["Cards"],
)
@api_view(["POST"])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
@throttle_classes([FinancialMutationThrottle])
def card_unblock(request, card_id):
    service_error = require_internal_service_auth(request)
    if service_error:
        return service_error
    customer = get_linked_customer(request)
    if customer is None:
        return error_response("No banking customer is linked to this login.", 403, "PERMISSION_DENIED")
    card = _owned_card(card_id, customer)
    if card is None:
        return error_response("Not found.", 404, "RESOURCE_NOT_FOUND")
    fingerprint = request_fingerprint("card_unblock", {"card_id": str(card_id)})

    def handler():
        return Response(BankCardSerializer(unblock_card(card_id, customer)).data, status=status.HTTP_200_OK)

    try:
        return run_idempotent(request, "card_unblock", fingerprint, handler)
    except OperationError as exc:
        return error_response(exc.detail, exc.status_code, exc.code)
