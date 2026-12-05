
from pathlib import Path

from ai.orchestrator import run_chat
from voice_engine.speech_to_text import transcribe_audio


def process_voice_message(audio_path, customer, language=None):
    """
    Convert customer speech into text and process it
    through the existing Bank Sahayak AI agent.
    """

    audio_path = Path(audio_path)

    # Step 1: Convert speech to text
    transcription = transcribe_audio(
        audio_path=audio_path,
        language=language,
    )

    user_message = transcription["text"]

    if not user_message.strip():
        raise ValueError("No speech could be recognized.")

    # Step 2: Send transcript to existing AI agent
    ai_result = run_chat(
        user_message=user_message,
        customer=customer,
    )

    # Step 3: Return combined result
    return {
        "transcript": user_message,
        "language": transcription["language"],
        "language_probability": transcription["language_probability"],
        "ai_response": ai_result["reply"],
        "tool_results": ai_result["tool_results"],
    }
