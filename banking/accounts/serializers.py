from rest_framework import serializers

from .models import Accounts

class AccountSerializer(serializers.ModelSerializer):
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    customer_name = serializers.CharField(
        source="customer.full_name",
        read_only=True,
    )

    class Meta:
        model = Accounts
        fields = [
            "account_number",
            "customer_name",
            "account_type",
            "balance",
            "currency",
            "account_status",
        ]
