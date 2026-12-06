"""Request and response contracts for the approval endpoints."""

from rest_framework import serializers


class ApprovalApproveSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(required=False, default=False)
    password = serializers.CharField(
        required=False,
        allow_blank=False,
        max_length=128,
        trim_whitespace=False,
        write_only=True,
    )
    otp = serializers.CharField(
        required=False,
        allow_blank=False,
        min_length=4,
        max_length=8,
        trim_whitespace=False,
        write_only=True,
    )


class ApprovalDenySerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=250,
    )


class ApprovalAuthSerializer(serializers.Serializer):
    confirm_required = serializers.BooleanField()
    password_required = serializers.BooleanField()
    otp_required = serializers.BooleanField()


class ApprovalDetailRowSerializer(serializers.Serializer):
    label = serializers.CharField()
    value = serializers.CharField(allow_null=True)


class ApprovalOTPStateSerializer(serializers.Serializer):
    required = serializers.BooleanField()
    sent = serializers.BooleanField()
    delivery = serializers.CharField()
    expires_at = serializers.DateTimeField(allow_null=True)


class ApprovalReviewSerializer(serializers.Serializer):
    approval_id = serializers.UUIDField()
    operation = serializers.CharField()
    operation_label = serializers.CharField()
    risk_tier = serializers.CharField()
    status = serializers.CharField()
    channel = serializers.CharField()
    created_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    auth = ApprovalAuthSerializer()
    details = ApprovalDetailRowSerializer(many=True)
    warnings = serializers.ListField(child=serializers.CharField())
    otp = ApprovalOTPStateSerializer()
    receipt = serializers.JSONField(allow_null=True)


class ApprovalResultSerializer(serializers.Serializer):
    approval_id = serializers.UUIDField()
    operation = serializers.CharField()
    status = serializers.CharField()
    receipt = serializers.JSONField(allow_null=True)
    follow_up = serializers.DictField(allow_null=True)


class ApprovalOTPResponseSerializer(serializers.Serializer):
    approval_id = serializers.UUIDField()
    otp_sent = serializers.BooleanField()
    expires_at = serializers.DateTimeField()
