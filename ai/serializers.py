from rest_framework import serializers
from django.conf import settings

from config.languages import LANGUAGE_CODES


class ChatHistoryTurnSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("user", "assistant"))
    content = serializers.CharField(
        max_length=4000,
        allow_blank=False,
        trim_whitespace=True,
    )


class ChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(
        max_length=2000,
        allow_blank=False,
        trim_whitespace=True,
    )
    language = serializers.ChoiceField(
        choices=[*LANGUAGE_CODES, "hinglish"],
        required=False,
        allow_null=True,
    )
    history = ChatHistoryTurnSerializer(
        many=True,
        required=False,
        default=list,
    )

    def validate_history(self, value):
        limit = getattr(settings, "AI_MAX_HISTORY_TURNS", 12)
        if limit <= 0:
            return []
        return value[-limit:]


class ToolResultSerializer(serializers.Serializer):
    tool = serializers.CharField()
    data = serializers.JSONField()


class ChatResponseSerializer(serializers.Serializer):
    reply = serializers.CharField()
    tool_results = ToolResultSerializer(many=True)
    language = serializers.CharField(required=False, allow_blank=True)


class ApprovalSummaryRequestSerializer(serializers.Serializer):
    approval_id = serializers.UUIDField()
    language = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=20,
    )


class ApprovalSummaryResponseSerializer(serializers.Serializer):
    approval_id = serializers.UUIDField()
    status = serializers.CharField()
    reply = serializers.CharField()
    receipt = serializers.JSONField(allow_null=True)