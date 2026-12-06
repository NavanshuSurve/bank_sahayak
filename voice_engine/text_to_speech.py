"""
Text-to-speech for the voice assistant, using neural Edge TTS voices.

This is the speaking counterpart of ``speech_to_text.py``: assistant
replies (already generated in the customer's language) are turned into
MP3 audio. Markdown formatting is stripped first so tables, bold
markers and list syntax are not read aloud.
"""

import asyncio
import re

import edge_tts

from config.languages import HINGLISH_VOICE, LANGUAGE_VOICES


class UnsupportedTTSLanguageError(ValueError):
    """No TTS voice exists for the requested language (e.g. Punjabi)."""

_HINGLISH_MARKERS = {
    "aapke", "batao", "chahiye", "dikha", "dikhao", "hai", "hain", "ka",
    "ke", "ki", "mere", "mera", "meri", "mujhe", "kaunsa",
}

MAX_SPEECH_CHARS = 3000


def _has_devanagari(text):
    return any("\u0900" <= char <= "\u097f" for char in (text or ""))


def clean_text_for_speech(text):
    """Strip Markdown so it is not spoken verbatim."""
    lines = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Markdown table separator row (|---|---|) — drop entirely.
        if "-" in line and re.fullmatch(r"\|?[\s:|-]+\|?", line):
            continue
        # Table cells become a comma-separated phrase.
        line = line.replace("|", ", ")
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^>\s?", "", line)
        line = re.sub(r"^[-*•]\s+", "", line)
        line = line.replace("**", "").replace("__", "").replace("`", "")
        line = re.sub(r"\*([^*\n]+)\*", r"\1", line)
        lines.append(line)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _resolve_voice(language, cleaned_text):
    normalized = language.strip().lower() if isinstance(language, str) else ""
    if normalized == "hinglish":
        return HINGLISH_VOICE
    if normalized in LANGUAGE_VOICES:
        voice = LANGUAGE_VOICES[normalized]
        if voice is None:
            raise UnsupportedTTSLanguageError(
                "Speech is not available for this language yet."
            )
        return voice
    if _has_devanagari(cleaned_text):
        return LANGUAGE_VOICES["hi"]
    words = re.findall(r"[a-z']+", cleaned_text.lower())
    if sum(word in _HINGLISH_MARKERS for word in words) >= 2:
        return HINGLISH_VOICE
    return LANGUAGE_VOICES["en"]


async def _synthesize_async(text, voice):
    chunks = []
    async for chunk in edge_tts.Communicate(text, voice).stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize_speech(text, language=None):
    """
    Synthesize ``text`` to MP3 bytes.

    Args:
        text: Assistant reply text (Markdown is stripped before speaking).
        language: "hi", "hinglish", "en", "auto" or None. When omitted or
            "auto", the voice is picked from the text itself (Devanagari
            -> Hindi, Roman Hinglish -> Hindi voice, otherwise English).

    Returns:
        MP3 audio bytes.

    Raises:
        ValueError: text is empty or too long.
        RuntimeError: synthesis returned no audio.
    """
    cleaned = clean_text_for_speech(text)
    if not cleaned:
        raise ValueError("No text to speak.")
    if len(cleaned) > MAX_SPEECH_CHARS:
        raise ValueError("Text is too long for speech synthesis.")

    voice = _resolve_voice(language, cleaned)
    audio = asyncio.run(_synthesize_async(cleaned, voice))
    if not audio:
        raise RuntimeError("Speech synthesis returned no audio.")
    return audio
