"""
One test for the STT service layer: transcribe_audio() on a real audio file.

Run from the project root:

    .venv\\Scripts\\python voice_engine\\test_stt_service.py
    .venv\\Scripts\\python voice_engine\\test_stt_service.py path\\to\\audio.m4a

Defaults to the bundled sample: voice_engine/recordings/hindi_test.m4a
"""

import sys
import time
from pathlib import Path

# Hindi transcripts cannot be printed through the default cp1252 console.
sys.stdout.reconfigure(encoding="utf-8")

# Allow running from the project root as well as from inside voice_engine/.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from voice_engine.speech_to_text import transcribe_audio


def test_transcribe_audio(audio_path=None):
    if audio_path is None:
        audio_path = Path(__file__).parent / "recordings" / "hindi_test.m4a"
    audio_path = Path(audio_path)

    start = time.perf_counter()
    result = transcribe_audio(audio_path)
    elapsed = time.perf_counter() - start

    print("Audio:", audio_path)
    print("Text:", result["text"])
    print("Language:", result["language"])
    print("Language probability:", result["language_probability"])
    print("Duration:", result["duration"])
    print(f"Time taken: {elapsed:.2f}s")

    assert isinstance(result, dict)
    assert result["text"].strip(), "transcript is empty"
    assert result["language"], "detected language is empty"
    assert 0.0 <= float(result["language_probability"]) <= 1.0
    assert float(result["duration"]) > 0

    print("PASS")


if __name__ == "__main__":
    audio = sys.argv[1] if len(sys.argv) > 1 else None
    test_transcribe_audio(audio)
