from rest_framework import exceptions as drf_exceptions
from rest_framework.views import exception_handler as drf_exception_handler


def _error_code(exc):
    if isinstance(exc, drf_exceptions.NotAuthenticated):
        return "AUTHENTICATION_REQUIRED"
    if isinstance(exc, drf_exceptions.AuthenticationFailed):
        return "INVALID_TOKEN"
    if isinstance(exc, drf_exceptions.PermissionDenied):
        return "PERMISSION_DENIED"
    if isinstance(exc, drf_exceptions.NotFound):
        return "RESOURCE_NOT_FOUND"
    if isinstance(exc, drf_exceptions.ValidationError):
        return "VALIDATION_ERROR"
    if isinstance(exc, drf_exceptions.Throttled):
        return "RATE_LIMIT_EXCEEDED"
    return "API_ERROR"


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    code = _error_code(exc)
    original = response.data
    if isinstance(exc, drf_exceptions.ValidationError):
        errors = original if isinstance(original, dict) else {"non_field_errors": original}
        detail = "Request validation failed."
    else:
        errors = {}
        detail = original.get("detail", str(original)) if isinstance(original, dict) else str(original)

    response.data = {"code": code, "detail": detail, "errors": errors}
    return response
