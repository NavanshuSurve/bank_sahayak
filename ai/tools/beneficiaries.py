from rest_framework import serializers

from banking.models import Beneficiary


GET_BENEFICIARIES_DEFINITION = {
    "type": "function",
    "function": {
        "name": "get_beneficiaries",
        "description": (
            "Retrieve the authenticated customer's saved "
            "beneficiaries, including display name, nickname, "
            "status, masked account number and whether the "
            "beneficiary can currently receive transfers."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
}


class GetBeneficiariesArguments(serializers.Serializer):
    pass


class AIBeneficiarySerializer(serializers.ModelSerializer):
    account_number = serializers.SerializerMethodField()
    currency = serializers.CharField(
        source="destination_account.currency",
        read_only=True,
    )
    usable = serializers.SerializerMethodField()

    class Meta:
        model = Beneficiary
        fields = (
            "display_name",
            "nickname",
            "status",
            "account_number",
            "currency",
            "usable",
        )

    def get_account_number(self, obj):
        number = str(obj.destination_account.account_number)
        return "XXXX" + number[-4:]

    def get_usable(self, obj):
        return (
            obj.status == Beneficiary.Status.ACTIVE
            and obj.destination_account.account_status == "ACTIVE"
        )


def get_beneficiaries(customer):
    """
    Retrieve customer-scoped beneficiary information.

    Destination account numbers are masked and beneficiary
    identifiers are not exposed to the model.
    """

    beneficiaries = (
        Beneficiary.objects
        .select_related("destination_account")
        .filter(owner_customer=customer)
        .order_by("display_name", "created_at", "beneficiary_id")
    )

    return {
        "beneficiaries": AIBeneficiarySerializer(
            beneficiaries,
            many=True,
        ).data,
    }
