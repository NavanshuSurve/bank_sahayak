
from pathlib import Path

from config.languages import LANGUAGE_CODES

from ai.orchestrator import run_chat
from voice_engine.speech_to_text import transcribe_audio


def process_voice_message(audio_path, customer, language=None, history=None):
    """
    Convert customer speech into text and process it
    through the existing Bank Sahayak AI agent.
    """

    audio_path = Path(audio_path)

    # Step 1: Convert speech to text. Only real Whisper language codes
    # force recognition; "hinglish"" means auto-detect the spoken language.
    stt_language = language if language in LANGUAGE_CODES else None
    transcription = transcribe_audio(
        audio_path=audio_path,
        language=stt_language,
    )

    user_message = transcription["text"]

    if not user_message.strip():
        raise ValueError("No speech could be recognized.")

    # Step 2: Send transcript to existing AI agent and reply in the
    # language the customer spoke (detected by STT), unless they picked
    # an explicit Hinglish response preference in the UI.
    response_language = (
        "hinglish" if language == "hinglish" else transcription["language"]
    )
    ai_result = run_chat(
        user_message=user_message,
        customer=customer,
        language=response_language,
        history=history,
    )

    # Step 3: Return combined result
    return {
        "transcript": user_message,
        "language": transcription["language"],
        "language_probability": transcription["language_probability"],
        "ai_response": ai_result["reply"],
        "tool_results": ai_result["tool_results"],
    }
