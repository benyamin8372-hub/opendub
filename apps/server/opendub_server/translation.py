from __future__ import annotations

import os
from threading import Lock

_translator = None
_translator_lock = Lock()


def _get_translator():
    global _translator
    if _translator is None:
        from huggingface_hub import snapshot_download
        from quickmt import Translator

        with _translator_lock:
            if _translator is None:
                model_path = snapshot_download(
                    os.getenv("OPENDUB_TRANSLATION_MODEL", "quickmt/quickmt-en-fa"),
                    ignore_patterns="eole-model/*",
                )
                _translator = Translator(
                    model_path,
                    device=os.getenv("OPENDUB_TRANSLATION_DEVICE", "cpu"),
                )
    return _translator


def translate_text(text: str) -> str:
    """Translate one English text fragment to Persian."""
    cleaned = text.strip()
    if not cleaned:
        return ""
    translated = _get_translator()(cleaned, beam_size=5)
    if not isinstance(translated, str) or not translated.strip():
        raise RuntimeError("Translation model returned an empty result")
    return translated.strip()


def translate_transcript(transcript: dict) -> dict:
    """Translate transcript segments while preserving their timestamps."""
    translated_segments = []
    for segment in transcript.get("segments", []):
        translated_segments.append(
            {
                "start": segment["start"],
                "end": segment["end"],
                "text": translate_text(segment["text"]),
            }
        )
    return {
        **transcript,
        "translated_text": " ".join(
            item["text"] for item in translated_segments if item["text"]
        ).strip(),
        "translated_segments": translated_segments,
        "target_language": "fa",
    }
