from django.db import connection
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from .api_contract_serializers import ErrorResponseSerializer, HealthResponseSerializer, ReadinessResponseSerializer


REQUIRED_TABLES = (
    "customers", "accounts", "transactions", "loans", "service_requests",
    "banking_bankcard", "banking_beneficiary",
)


@extend_schema(operation_id="health", responses=HealthResponseSerializer, tags=["Operations"])
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


@extend_schema(operation_id="readiness", responses={200: ReadinessResponseSerializer, 503: ReadinessResponseSerializer}, tags=["Operations"])
@api_view(["GET"])
@permission_classes([AllowAny])
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
            for table in REQUIRED_TABLES:
                cursor.execute("SELECT to_regclass(%s)", (f"public.{table}",))
                if cursor.fetchone()[0] is None:
                    raise RuntimeError("required ledger table unavailable")
    except Exception:
        return Response(
            {"status": "not_ready", "checks": {"database": "unavailable", "ledger_tables": "unavailable"}},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ready", "checks": {"database": "ok", "ledger_tables": "ok"}})
