from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.conf import settings

from drf_spectacular.utils import extend_schema

from banking.common import get_linked_customer
from banking.common import error_response

from .serializers import (
    ChatRequestSerializer,
    ChatResponseSerializer,
)
from .exceptions import AIServiceError
from .throttles import AIChatThrottle


def run_chat(*args, **kwargs):
    """Load the legacy orchestrator only when the endpoint is enabled."""
    from .orchestrator import run_chat as orchestrate

    return orchestrate(*args, **kwargs)


@extend_schema(
    tags=["AI"],
    request=ChatRequestSerializer,
    responses={
        200: ChatResponseSerializer,
        400: None,
        401: None,
        403: None,
        429: None,
        503: None,
    },
    summary="Chat with Bank Sahayak",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([AIChatThrottle])
def chat(request):

    if not settings.ENABLE_LEGACY_AI:
        return error_response("The legacy AI endpoint is disabled for this environment.", status.HTTP_503_SERVICE_UNAVAILABLE, "SERVICE_UNAVAILABLE")

    serializer = ChatRequestSerializer(
        data=request.data
    )
    serializer.is_valid(raise_exception=True)

    customer = get_linked_customer(request)

    if customer is None:
        return error_response("No linked customer account.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    try:
        result = run_chat(
            user_message=serializer.validated_data["message"],
            customer=customer,
            language=serializer.validated_data.get("language"),
        )

    except AIServiceError:
        return error_response("AI service is temporarily unavailable.", status.HTTP_503_SERVICE_UNAVAILABLE, "SERVICE_UNAVAILABLE")

    return Response(
        ChatResponseSerializer(result).data,
        status=status.HTTP_200_OK,
    )
