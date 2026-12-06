from rest_framework import serializers

from config.languages import LANGUAGE_CODES


class VoiceTranscriptionSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.ChoiceField(
        choices=[*LANGUAGE_CODES, "hinglish"],
        required=False,
        allow_null=True,
    )


class VoiceSpeechSerializer(serializers.Serializer):
    text = serializers.CharField(
        max_length=3000,
        allow_blank=False,
        trim_whitespace=True,
    )
    language = serializers.ChoiceField(
        choices=[*LANGUAGE_CODES, "hinglish"],
        required=False,
        allow_null=True,
    )


class VoiceChatSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.ChoiceField(
        choices=[*LANGUAGE_CODES, "hinglish"],
        required=False,
        allow_null=True,
    )
    history = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=20000,
    )