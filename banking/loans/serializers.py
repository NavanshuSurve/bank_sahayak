import uuid
from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from .models import Loans


class LoanSerializer(serializers.ModelSerializer):
    loan_id = serializers.UUIDField(read_only=True)
    principal_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    annual_interest_rate = serializers.DecimalField(max_digits=5, decimal_places=2)
    outstanding_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    class Meta:
        model = Loans
        fields = [
            "loan_id",
            "loan_type",
            "principal_amount",
            "annual_interest_rate",
            "tenure_months",
            "outstanding_amount",
            "loan_status",
            "created_at",
        ]


class LoanCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a loan request (status defaults to PENDING)."""

    principal_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    annual_interest_rate = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal("0"))
    tenure_months = serializers.IntegerField(min_value=1)
    outstanding_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, min_value=Decimal("0"))
    class Meta:
        model = Loans
        fields = [
            "loan_type",
            "principal_amount",
            "annual_interest_rate",
            "tenure_months",
            "outstanding_amount",
        ]

    def create(self, validated_data):
        if validated_data.get("outstanding_amount") is None:
            validated_data["outstanding_amount"] = validated_data["principal_amount"]
        validated_data["loan_status"] = "PENDING"
        validated_data["created_at"] = timezone.now()
        return Loans.objects.create(loan_id=uuid.uuid4(), **validated_data)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({name: "Unsupported field." for name in unknown})
        return attrs
