from rest_framework import serializers

from .accounts.serializers import AccountSerializer
from .loans.serializers import LoanSerializer
from .service_requests.serializers import ServiceRequestSerializer
from .transactions.serializers import TransactionDetailSerializer, TransactionSerializer
from .cards.serializers import BankCardSerializer
from .beneficiaries.serializers import BeneficiarySerializer


class ErrorResponseSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()
    errors = serializers.DictField(required=False)


class LoginResponseSerializer(serializers.Serializer):
    token = serializers.CharField()


class RegistrationResponseSerializer(serializers.Serializer):
    message = serializers.CharField()
    username = serializers.CharField()
    token = serializers.CharField()


class IdentityResponseSerializer(serializers.Serializer):
    username = serializers.CharField()
    customer_code = serializers.CharField()
    full_name = serializers.CharField()


class PaginatedTransactionResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = TransactionSerializer(many=True)


class PaginatedLoanResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = LoanSerializer(many=True)


class PaginatedServiceRequestResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = ServiceRequestSerializer(many=True)


class PaginatedCardResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = BankCardSerializer(many=True)


class PaginatedBeneficiaryResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = BeneficiarySerializer(many=True)


class HealthResponseSerializer(serializers.Serializer):
    status = serializers.CharField()


class ReadinessResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    checks = serializers.DictField()


class AccountListResponseSerializer(AccountSerializer):
    pass


class TransactionDetailResponseSerializer(TransactionDetailSerializer):
    pass
