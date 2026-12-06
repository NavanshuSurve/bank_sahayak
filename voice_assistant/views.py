
import json
import logging
import os
import tempfile

from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ai.exceptions import AIServiceError
from voice_engine.text_to_speech import UnsupportedTTSLanguageError
from banking.common import get_linked_customer

from .serializers import (
    VoiceTranscriptionSerializer,
    VoiceChatSerializer,
    VoiceSpeechSerializer,
)
from .services.voice_service import (
    transcribe_voice,
    chat_with_voice,
    synthesize_voice,
)

logger = logging.getLogger(__name__)


def save_temporary_audio(audio_file):
    """
    Save uploaded audio to a temporary file.
    Returns the temporary file path.
    """
    suffix = os.path.splitext(audio_file.name)[1] or ".audio"

    temp_file = tempfile.NamedTemporaryFile(
        suffix=suffix,
        delete=False,
    )

    try:
        for chunk in audio_file.chunks():
            temp_file.write(chunk)

        temp_file.close()
        return temp_file.name

    except Exception:
        temp_file.close()
        if os.path.exists(temp_file.name):
            os.remove(temp_file.name)
        raise


def remove_temporary_audio(audio_path):
    """Remove temporary audio after processing."""
    if audio_path and os.path.exists(audio_path):
        os.remove(audio_path)


def parse_history(raw):
    """Parse the client-supplied conversation history for voice chat.

    Only user/assistant text turns are kept. The raw field is a JSON string
    because the voice endpoint is multipart.
    """
    if not raw:
        return []
    try:
        turns = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        raise ValueError("Invalid conversation history.")
    if not isinstance(turns, list):
        raise ValueError("Invalid conversation history.")
    return [
        {"role": turn["role"], "content": turn["content"]}
        for turn in turns
        if isinstance(turn, dict)
        and turn.get("role") in ("user", "assistant")
        and isinstance(turn.get("content"), str)
        and turn["content"].strip()
    ]


@extend_schema(request=VoiceTranscriptionSerializer)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def voice_transcribe(request):
    serializer = VoiceTranscriptionSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    audio_path = None

    try:
        audio_path = save_temporary_audio(
            serializer.validated_data["audio"]
        )

        result = transcribe_voice(
            audio_path=audio_path,
            language=serializer.validated_data.get("language"),
        )

        return Response(
            {
                "success": True,
                "transcript": result["text"],
                "language": result["language"],
                "language_probability": result["language_probability"],
                "duration": result["duration"],
            },
            status=status.HTTP_200_OK,
        )

    except Exception:
        logger.exception("Voice transcription failed")

        return Response(
            {
                "success": False,
                "error": "Audio transcription failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    finally:
        remove_temporary_audio(audio_path)


@extend_schema(request=VoiceSpeechSerializer)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def voice_speak(request):
    """Synthesize assistant text (in the customer's language) to MP3."""
    serializer = VoiceSpeechSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        audio = synthesize_voice(
            text=serializer.validated_data["text"],
            language=serializer.validated_data.get("language"),
        )
    except UnsupportedTTSLanguageError as exc:
        return Response(
            {
                "success": False,
                "code": "TTS_LANGUAGE_UNSUPPORTED",
                "error": str(exc) or "Speech is not available for this language yet.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    except ValueError as exc:
        return Response(
            {
                "success": False,
                "error": str(exc) or "Invalid speech request.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    except Exception:
        # Never log the text itself: replies can contain account data.
        logger.exception("Speech synthesis failed")
        return Response(
            {
                "success": False,
                "error": "Speech synthesis is temporarily unavailable.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    response = HttpResponse(audio, content_type="audio/mpeg")
    response["Content-Disposition"] = 'inline; filename="speech.mp3"'
    response["Cache-Control"] = "no-store"
    return response


@extend_schema(request=VoiceChatSerializer)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def voice_chat(request):
    serializer = VoiceChatSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    audio_path = None

    try:
        # Resolve customer using the authenticated user.
        customer = get_linked_customer(request)

        if customer is None:
            return Response(
                {
                    "success": False,
                    "error": "No banking customer is linked to this login.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        audio_path = save_temporary_audio(
            serializer.validated_data["audio"]
        )

        result = chat_with_voice(
            audio_path=audio_path,
            customer=customer,
            language=serializer.validated_data.get("language"),
            history=parse_history(serializer.validated_data.get("history")),
        )

        return Response(
            {
                "success": True,
                "transcript": result["transcript"],
                "language": result["language"],
                "language_probability": result["language_probability"],
                "ai_response": result["ai_response"],
                "tool_results": result["tool_results"],
            },
            status=status.HTTP_200_OK,
        )

    except AIServiceError:
        return Response(
            {
                "success": False,
                "error": "AI service is temporarily unavailable.",
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    except ValueError as exc:
        return Response(
            {
                "success": False,
                "error": str(exc) or "Invalid voice request.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    except Exception:
        logger.exception("Voice chat processing failed")

        return Response(
            {
                "success": False,
                "error": "Voice chat processing failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    finally:
        remove_temporary_audio(audio_path)
