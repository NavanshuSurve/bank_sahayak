"""
Supported Indian languages for the voice/text assistant.

This is the single registry shared by:
- STT forcing (Whisper language codes in ``voice_ai_service``),
- response-language labels injected into the LLM prompt
  (``ai.orchestrator``),
- API serializers for the voice/text endpoints, and
- TTS voice selection (``voice_engine.text_to_speech``).

Odia is intentionally absent: faster-whisper has no Odia language code,
so Odia speech cannot be reliably transcribed. Sanskrit is likewise
excluded (no TTS voice, rarely spoken). "hinglish" is not a Whisper
code; it is a response-style preference handled separately everywhere.
"""

# Prompt labels, keyed by ISO 639-1 code.
LANGUAGE_LABELS = {
    "hi": "Hindi (Devanagari script)",
    "mr": "Marathi (Devanagari script)",
    "ne": "Nepali (Devanagari script)",
    "bn": "Bengali",
    "te": "Telugu",
    "ta": "Tamil",
    "ur": "Urdu",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "pa": "Punjabi (Gurmukhi script)",
    "as": "Assamese",
    "en": "English",
}

HINGLISH_LABEL = "Hinglish (Hindi written in Roman script, mixed with English)"

# Codes accepted from clients (serializers / UI preference).
LANGUAGE_CODES = list(LANGUAGE_LABELS)

# Edge TTS neural voices per code. None means no Edge voice exists for
# the language (Punjabi, Assamese): speech synthesis then reports the
# language as unsupported and the frontend falls back to browser voices.
LANGUAGE_VOICES = {
    "hi": "hi-IN-SwaraNeural",
    "mr": "mr-IN-AarohiNeural",
    "ne": "ne-NP-HemkalaNeural",
    "bn": "bn-IN-TanishaaNeural",
    "te": "te-IN-ShrutiNeural",
    "ta": "ta-IN-PallaviNeural",
    "ur": "ur-IN-GulNeural",
    "gu": "gu-IN-DhwaniNeural",
    "kn": "kn-IN-SapnaNeural",
    "ml": "ml-IN-SobhanaNeural",
    "pa": None,
    "as": None,
    "en": "en-IN-NeerjaNeural",
}

HINGLISH_VOICE = LANGUAGE_VOICES["hi"]
