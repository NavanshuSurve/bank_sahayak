
from voice_engine.speech_to_text import transcribe_audio
from voice_engine.voice_ai_service import process_voice_message


def transcribe_voice(audio_path, language=None):
    return transcribe_audio(
        audio_path=audio_path,
        language=language,
    )


def chat_with_voice(audio_path, customer, language=None):
    return process_voice_message(
        audio_path=audio_path,
        customer=customer,
        language=language,
    )
