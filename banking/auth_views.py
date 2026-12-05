
from django.contrib.auth import authenticate
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .auth_serializers import CustomerRegistrationSerializer, LoginSerializer


@extend_schema(
    request=CustomerRegistrationSerializer,
    responses={
        201: inline_serializer(
            name="RegisterResponse",
            fields={
                "message": serializers.CharField(),
                "username": serializers.CharField(),
                "token": serializers.CharField(),
            },
        )
    },
)
@api_view(["POST"])
@permission_classes([AllowAny])
def register_customer(request):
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

@extend_schema(
    request=LoginSerializer,
    responses={
        200: inline_serializer(
            name="LoginResponse",
            fields={"token": serializers.CharField()},
        )
    },
)
@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]
    if not username or not password:
        return Response(
            {"detail": "Username and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(username=username, password=password)

    if user is None:
        return Response(
            {"detail": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    token, _ = Token.objects.get_or_create(user=user)

    return Response({"token": token.key})


@extend_schema(
    responses=inline_serializer(
        name="MeResponse",
        fields={
            "username": serializers.CharField(),
            "customer_code": serializers.CharField(),
            "full_name": serializers.CharField(),
        },
    )
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    profile = getattr(request.user, "customer_profile", None)

    if profile is None:
        return Response(
            {"detail": "No banking customer is linked to this login."},
            status=status.HTTP_403_FORBIDDEN,
        )

    return Response(
        {
            "username": request.user.username,
            "customer_code": profile.customer.customer_code,
            "full_name": profile.customer.full_name,
        }
    )
