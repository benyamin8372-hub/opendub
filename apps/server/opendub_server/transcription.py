from __future__ import annotations

import os
from pathlib import Path
from threading import Lock

_model = None
_model_lock = Lock()


def transcribe_audio(audio_path: str | Path) -> dict:
    """Transcribe audio with a lazily loaded faster-whisper model."""
    global _model
    from faster_whisper import WhisperModel

    with _model_lock:
        if _model is None:
            _model = WhisperModel(
                os.getenv("OPENDUB_WHISPER_MODEL", "small"),
                device=os.getenv("OPENDUB_WHISPER_DEVICE", "cpu"),
                compute_type=os.getenv("OPENDUB_WHISPER_COMPUTE_TYPE", "int8"),
            )

    segments, info = _model.transcribe(
        str(audio_path),
        beam_size=5,
        vad_filter=True,
    )
    items = [
        {
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "text": segment.text.strip(),
        }
        for segment in segments
    ]
    return {
        "language": info.language,
        "language_probability": round(info.language_probability, 4),
        "duration": round(info.duration, 3),
        "segments": items,
        "text": " ".join(item["text"] for item in items).strip(),
    }
