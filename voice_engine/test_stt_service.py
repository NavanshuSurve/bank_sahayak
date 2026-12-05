from pathlib import Path
from speech_to_text import transcribe_audio

audio_path = (
    Path(__file__).parent
    / "recordings"
    / "hindi_test.m4a"
)

result = transcribe_audio(audio_path)

print("\n--- TRANSCRIPTION RESULT ---")
print("Text:", result["text"])
print("Language:", result["language"])
print("Confidence:", result["language_probability"])
print("Duration:", result["duration"])