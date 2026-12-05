from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes

from banking.models import CARD_REASONS, BankCard


def mask_account_number(account_number):
    value = str(account_number)
    return f"****{value[-4:]}" if len(value) >= 4 else "****"


class BankCardSerializer(serializers.ModelSerializer):
    account_number_masked = serializers.SerializerMethodField()

    class Meta:
        model = BankCard
        fields = [
            "card_id", "card_last_four", "card_label", "card_type", "status",
            "issued_at", "blocked_at", "block_reason", "account_number_masked",
        ]

    @extend_schema_field(OpenApiTypes.STR)
    def get_account_number_masked(self, obj):
        return mask_account_number(obj.account.account_number)


class CardBlockSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=32)

    def to_internal_value(self, data):
        if isinstance(data, dict) and isinstance(data.get("reason"), str):
            data = {**data, "reason": data["reason"].strip().upper()}
        return super().to_internal_value(data)

    def validate_reason(self, value):
        if value not in CARD_REASONS:
            raise serializers.ValidationError("Unsupported card block reason.")
        return value
