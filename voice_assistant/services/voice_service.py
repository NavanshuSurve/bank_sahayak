
from config.languages import LANGUAGE_CODES

from voice_engine.speech_to_text import transcribe_audio
from voice_engine.text_to_speech import synthesize_speech
from voice_engine.voice_ai_service import process_voice_message


def transcribe_voice(audio_path, language=None):
    # "hinglish" is a response-language preference, not a Whisper code:
    # auto-detect the spoken language for such requests.
    return transcribe_audio(
        audio_path=audio_path,
        language=language if language in LANGUAGE_CODES else None,
    )


def synthesize_voice(text, language=None):
    return synthesize_speech(text=text, language=language)


def chat_with_voice(audio_path, customer, language=None, history=None):
    return process_voice_message(
        audio_path=audio_path,
        customer=customer,
        language=language,
        history=history,
    )
