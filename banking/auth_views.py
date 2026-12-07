
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.conf import settings

from .auth_serializers import CustomerRegistrationSerializer, LoginSerializer
from drf_spectacular.utils import extend_schema
from .throttles import LoginThrottle, RegistrationThrottle
from .common import error_response
from .api_contract_serializers import ErrorResponseSerializer, IdentityResponseSerializer, LoginResponseSerializer, RegistrationResponseSerializer

@extend_schema(operation_id="register_customer", request=CustomerRegistrationSerializer, responses={201: RegistrationResponseSerializer, 400: ErrorResponseSerializer, 403: ErrorResponseSerializer}, tags=["Authentication"])
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([RegistrationThrottle])
def register_customer(request):
    if not settings.ALLOW_PUBLIC_REGISTRATION:
        return error_response("Public registration is disabled for this environment.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")
    serializer = CustomerRegistrationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()

    token, _ = Token.objects.get_or_create(user=user)

    return Response(
        {
            "message": "Demo account created.",
            "username": user.username,
            "token": token.key,
        },
        status=status.HTTP_201_CREATED,
    )

@extend_schema(operation_id="login", request=LoginSerializer, responses={200: LoginResponseSerializer, 400: ErrorResponseSerializer, 401: ErrorResponseSerializer, 429: ErrorResponseSerializer}, tags=["Authentication"])
@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]
    if not username or not password:
        return error_response("Username and password are required.", status.HTTP_400_BAD_REQUEST, "VALIDATION_ERROR")

    user = authenticate(username=username, password=password)

    if user is None:
        return error_response("Invalid username or password.", status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS")

    token, _ = Token.objects.get_or_create(user=user)

    return Response({"token": token.key})


@extend_schema(operation_id="identity", responses={200: IdentityResponseSerializer, 403: ErrorResponseSerializer}, tags=["Authentication"])
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    profile = getattr(request.user, "customer_profile", None)

    if profile is None:
        return error_response("No banking customer is linked to this login.", status.HTTP_403_FORBIDDEN, "PERMISSION_DENIED")

    return Response(
        {
            "username": request.user.username,
            "customer_code": profile.customer.customer_code,
            "full_name": profile.customer.full_name,
        }
    )
