from rest_framework import serializers

from banking.models import BankCard


GET_CARDS_DEFINITION = {
    "type": "function",
    "function": {
        "name": "get_cards",
        "description": (
            "Retrieve the authenticated customer's bank cards, "
            "including card label, last four digits, type, status "
            "and the masked account number they belong to."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
}


class GetCardsArguments(serializers.Serializer):
    pass


class AICardSerializer(serializers.ModelSerializer):
    account_number = serializers.SerializerMethodField()

    class Meta:
        model = BankCard
        fields = (
            "card_last_four",
            "card_label",
            "card_type",
            "status",
            "block_reason",
            "account_number",
        )

    def get_account_number(self, obj):
        number = str(obj.account.account_number)
        return "XXXX" + number[-4:]


def get_cards(customer):
    """
    Retrieve customer-scoped card information.

    Only the last four card digits and a masked account number are
    exposed; no card identifiers are returned to the model.
    """

    cards = (
        BankCard.objects
        .select_related("account")
        .filter(account__customer=customer)
        .order_by("card_label", "card_id")
    )

    return {
        "cards": AICardSerializer(
            cards,
            many=True,
        ).data,
    }
