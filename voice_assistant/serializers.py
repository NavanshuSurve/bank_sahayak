from rest_framework import serializers


class VoiceTranscriptionSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.ChoiceField(
        choices=["hi", "en"],
        required=False,
        allow_null=True,
    )


class VoiceChatSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.ChoiceField(
        choices=["hi", "en"],
        required=False,
        allow_null=True,
    )