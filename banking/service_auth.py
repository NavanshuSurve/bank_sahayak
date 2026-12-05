"""Internal orchestration-service authentication for sensitive integration routes."""

import hmac

from django.conf import settings

from .common import error_response


SERVICE_AUTH_ERROR_CODE = "INTERNAL_SERVICE_AUTH_REQUIRED"


def require_internal_service_auth(request):
    """Return an error response unless the trusted service key is valid.

    Missing configuration fails closed when the integration policy is enabled.
    The key is compared in constant time and is never included in responses or
    logs. Customer authentication and ownership checks remain separate.
    """
    if not settings.REQUIRE_INTERNAL_SERVICE_AUTH:
        return None

    configured = settings.BANK_SAHAYAK_SERVICE_KEY or ""
    provided = request.headers.get("X-BankSahayak-Service-Key", "")
    if not configured or not provided or not hmac.compare_digest(provided, configured):
        return error_response(
            "Internal service authentication is required.",
            403,
            SERVICE_AUTH_ERROR_CODE,
        )
    return None
