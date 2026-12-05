from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes

from banking.models import Beneficiary
from banking.cards.serializers import mask_account_number


class BeneficiarySearchSerializer(serializers.Serializer):
    search = serializers.CharField(max_length=100, required=False, allow_blank=False, trim_whitespace=True)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({name: "Unsupported query parameter." for name in unknown})
        return attrs


class BeneficiarySerializer(serializers.ModelSerializer):
    account_number_masked = serializers.SerializerMethodField()
    currency = serializers.CharField(source="destination_account.currency", read_only=True)
    usable = serializers.SerializerMethodField()
    unusable_reason = serializers.SerializerMethodField()

    class Meta:
        model = Beneficiary
        fields = [
            "beneficiary_id", "display_name", "nickname", "status",
            "account_number_masked", "currency", "usable", "unusable_reason",
            "created_at", "updated_at",
        ]

    @extend_schema_field(OpenApiTypes.STR)
    def get_account_number_masked(self, obj):
        return mask_account_number(obj.destination_account.account_number)

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_usable(self, obj):
        return obj.status == Beneficiary.Status.ACTIVE and obj.destination_account.account_status == "ACTIVE"

    @extend_schema_field(OpenApiTypes.STR)
    def get_unusable_reason(self, obj):
        if obj.status != Beneficiary.Status.ACTIVE:
            return "BENEFICIARY_INACTIVE"
        if obj.destination_account.account_status != "ACTIVE":
            return "DESTINATION_ACCOUNT_INACTIVE"
        return None


class BeneficiaryResolutionSerializer(serializers.Serializer):
    beneficiary_id = serializers.UUIDField()
    destination_account_number = serializers.CharField(allow_null=True, required=False)
    currency = serializers.CharField(allow_null=True, required=False)
    usable = serializers.BooleanField()
    reason = serializers.CharField(allow_null=True, required=False)
