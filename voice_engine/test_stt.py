
import os
import sysconfig
from pathlib import Path
import time

# Configure NVIDIA DLL directories
site_packages = Path(sysconfig.get_paths()["purelib"])

dll_directories = [
    site_packages / "nvidia" / "cudnn" / "bin",
    site_packages / "nvidia" / "cublas" / "bin",
    site_packages / "nvidia" / "cuda_nvrtc" / "bin",
    Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin"),
]

dll_handles = []

for directory in dll_directories:
    if directory.is_dir():
        dll_handles.append(os.add_dll_directory(str(directory)))

from faster_whisper import WhisperModel

print("Loading Whisper Small on RTX 4060...")

model = WhisperModel(
    "small",
    device="cuda",
    compute_type="float16"
)

audio_path = Path(__file__).parent / "recordings" / "hindi_test.m4a"
if not audio_path.exists():
    raise FileNotFoundError(f"Audio file not found: {audio_path}")

print("Audio file:", audio_path)

print("\nStarting transcription...")
start = time.time()

segments, info = model.transcribe(
    str(audio_path),
    beam_size=5,
    vad_filter=True
)

segments = list(segments)

print("\nDetected language:", info.language)
print("Language probability:", info.language_probability)

print("\nTranscription:")

for segment in segments:
    print(segment.text)

print("\nProcessing time:", round(time.time() - start, 2), "seconds")
