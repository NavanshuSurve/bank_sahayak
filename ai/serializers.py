from rest_framework import serializers

from config.languages import LANGUAGE_CODES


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


class ToolResultSerializer(serializers.Serializer):
    tool = serializers.CharField()
    data = serializers.JSONField()


class ChatResponseSerializer(serializers.Serializer):
    reply = serializers.CharField()
    tool_results = ToolResultSerializer(many=True)
    language = serializers.CharField(required=False, allow_blank=True)