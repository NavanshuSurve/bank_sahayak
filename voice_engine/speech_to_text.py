
import os
import sysconfig
from pathlib import Path
from functools import lru_cache

from faster_whisper import WhisperModel


# --------------------------------------------------
# CUDA DLL configuration (Windows)
# --------------------------------------------------

SITE_PACKAGES = Path(sysconfig.get_paths()["purelib"])

DLL_DIRECTORIES = [
    SITE_PACKAGES / "nvidia" / "cudnn" / "bin",
    SITE_PACKAGES / "nvidia" / "cublas" / "bin",
    SITE_PACKAGES / "nvidia" / "cuda_nvrtc" / "bin",
    Path(
        r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin"
    ),
]

_DLL_HANDLES = []

for directory in DLL_DIRECTORIES:
    if directory.is_dir():
        _DLL_HANDLES.append(
            os.add_dll_directory(str(directory))
        )


# --------------------------------------------------
# Whisper configuration
# --------------------------------------------------

MODEL_SIZE = "small"
DEVICE = "cuda"
COMPUTE_TYPE = "float16"


@lru_cache(maxsize=1)
def get_whisper_model():
    """
    Load Whisper once and reuse it for subsequent requests.
    """

    print("Loading Faster-Whisper model...")

    model = WhisperModel(
        MODEL_SIZE,
        device=DEVICE,
        compute_type=COMPUTE_TYPE,
    )

    print("Faster-Whisper model loaded.")

    return model


# --------------------------------------------------
# Speech-to-text
# --------------------------------------------------

def transcribe_audio(audio_path, language=None):
    """
    Transcribe an audio file using Faster-Whisper.

    Args:
        audio_path: Path to the audio file.
        language: Optional language code, e.g. 'hi' or 'en'.
                  None enables automatic language detection.

    Returns:
        Dictionary containing transcript and language metadata.
    """

    audio_path = Path(audio_path)

    if not audio_path.exists():
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

    if not audio_path.is_file():
        raise ValueError("Audio path must point to a file.")

    model = get_whisper_model()

    segments, info = model.transcribe(
        str(audio_path),
        language=language,
        beam_size=5,
        vad_filter=True,
    )

    # Transcription is executed when the generator is consumed.
    segments = list(segments)

    transcript = " ".join(
        segment.text.strip()
        for segment in segments
    ).strip()

    return {
        "text": transcript,
        "language": info.language,
        "language_probability": info.language_probability,
        "duration": info.duration,
    }
