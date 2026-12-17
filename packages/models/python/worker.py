#!/usr/bin/env python3
"""Local English ASR worker for OpenDub. Writes one JSON result to stdout."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="OpenDub faster-whisper worker")
    parser.add_argument("media_path", type=Path)
    parser.add_argument("--model", default="base", choices=[
        "tiny", "base", "small", "medium", "large-v3"
    ])
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    parser.add_argument(
        "--compute-type", default="int8",
        choices=["int8", "float16", "float32"]
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.media_path.is_file():
        print(f"Input media file not found: {args.media_path}", file=sys.stderr)
        return 2

    try:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            args.model,
            device=args.device,
            compute_type=args.compute_type
        )
        segments, info = model.transcribe(
            str(args.media_path),
            language="en",
            beam_size=5,
            vad_filter=True
        )

        result_segments = []
        for segment in segments:
            text = segment.text.strip()
            if text:
                result_segments.append({
                    "start": max(0.0, float(segment.start)),
                    "end": max(0.0, float(segment.end)),
                    "text": text
                })

        result = {
            "language": "en",
            "duration": max(0.0, float(info.duration)),
            "model": args.model,
            "segments": result_segments
        }
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as error:  # surfaced to the TypeScript caller via stderr
        print(f"faster-whisper failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
