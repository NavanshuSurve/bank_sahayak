"""Reusable wrapper that makes money-movement endpoints idempotent."""

import json
import hashlib
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import status
from rest_framework.response import Response

from .models import IdempotencyRecord

User = get_user_model()


def _json_safe(value):
    """Convert DRF response data into plain JSON-serialisable values."""
    return json.loads(json.dumps(value, default=str))


def _canonical_value(value):
    """Return a deterministic JSON-compatible representation."""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {str(key): _canonical_value(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_canonical_value(item) for item in value]
    return value


def request_fingerprint(operation, parameters):
    """Hash validated effective operation parameters, never raw request data."""
    canonical = {
        "operation": operation,
        "parameters": _canonical_value(parameters),
    }
    payload = json.dumps(
        canonical,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _conflict(detail, code="IDEMPOTENCY_CONFLICT"):
    return Response(
        {"detail": detail, "code": code},
        status=status.HTTP_409_CONFLICT,
    )


def run_idempotent(request, operation, fingerprint, handler):
    """Run ``handler`` once per (user, Idempotency-Key) pair.

    Repeating a request with the same key, operation, and fingerprint replays
    the stored response instead of performing the money movement again.

    The user-row lock serializes reservations for a user. The reservation,
    financial handler, and response persistence share one database transaction,
    so a failed handler cannot leave a committed reservation behind.
    """
    key = (request.headers.get("Idempotency-Key") or "").strip()
    if not key:
        return Response(
            {"detail": "Idempotency-Key header is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if len(key) > 255:
        return Response(
            {"detail": "Idempotency-Key header is too long."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        # Serialise concurrent requests that carry the same key for this user.
        User.objects.select_for_update().get(pk=request.user.pk)

        record = (
            IdempotencyRecord.objects.select_for_update()
            .filter(user=request.user, key=key)
            .first()
        )
        if record is not None:
            if record.operation != operation:
                return _conflict(
                    "Idempotency-Key was already used for a different operation."
                )
            if not record.request_fingerprint or record.response_data is None:
                return _conflict(
                    "This legacy idempotency record cannot be verified safely.",
                    code="IDEMPOTENCY_LEGACY_RECORD_UNVERIFIABLE",
                )
            if record.request_fingerprint != fingerprint:
                return _conflict(
                    "Idempotency-Key was already used with different parameters."
                )
            return Response(
                record.response_data,
                status=record.response_status or status.HTTP_200_OK,
            )

        record = IdempotencyRecord.objects.create(
            user=request.user,
            key=key,
            operation=operation,
            request_fingerprint=fingerprint,
        )
        response = handler()
        record.response_status = response.status_code
        record.response_data = _json_safe(response.data)
        record.save(update_fields=["response_status", "response_data"])
        return response
