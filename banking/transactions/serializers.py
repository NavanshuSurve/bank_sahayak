from rest_framework import serializers

from .models import Transactions


class TransactionSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    class Meta:
        model = Transactions
        fields = [
            "reference_number",
            "transaction_type",
            "amount",
            "description",
            "transaction_status",
            "occurred_at",
        ]


class TransactionDetailSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    account_number = serializers.CharField(
        source="account.account_number",
        read_only=True,
    )
    customer_name = serializers.CharField(
        source="account.customer.full_name",
        read_only=True,
    )

    class Meta:
        model = Transactions
        fields = [
            "reference_number",
            "account_number",
            "customer_name",
            "transaction_type",
            "amount",
            "description",
            "transaction_status",
            "occurred_at",
        ]
