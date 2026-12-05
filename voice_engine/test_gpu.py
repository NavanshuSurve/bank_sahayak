
import os
import sysconfig
from pathlib import Path

# Get the correct site-packages directory
site_packages = Path(sysconfig.get_paths()["purelib"])

print("Site packages:", site_packages)

dll_directories = [
    site_packages / "nvidia" / "cudnn" / "bin",
    site_packages / "nvidia" / "cublas" / "bin",
    site_packages / "nvidia" / "cuda_nvrtc" / "bin",
    Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin"),
]

# Keep handles alive while the model runs
dll_handles = []

print("\nLoading NVIDIA DLL directories...")

for directory in dll_directories:
    if directory.is_dir():
        dll_handles.append(os.add_dll_directory(str(directory)))
        print("[OK]", directory)
    else:
        print("[MISSING]", directory)

print("\nChecking CUDA...")

import ctranslate2

print("CTranslate2:", ctranslate2.__version__)
print("CUDA devices:", ctranslate2.get_cuda_device_count())

if ctranslate2.get_cuda_device_count() < 1:
    raise RuntimeError("CUDA GPU not detected")

print("\nInitializing Faster Whisper...")

from faster_whisper import WhisperModel

model = WhisperModel(
    "small",
    device="cuda",
    compute_type="float16"
)

print("\nSUCCESS! Faster Whisper initialized on GPU.")
