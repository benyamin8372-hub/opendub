from __future__ import annotations


def _timestamp(seconds: float, separator: str = ",") -> str:
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return (
        f"{hours:02d}:{minutes:02d}:{whole_seconds:02d}"
        f"{separator}{millis:03d}"
    )


def render_srt(segments: list[dict]) -> str:
    blocks = []
    for index, segment in enumerate(segments, start=1):
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        blocks.append(
            f"{index}\n"
            f"{_timestamp(segment['start'])} --> {_timestamp(segment['end'])}\n"
            f"{text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def render_vtt(segments: list[dict]) -> str:
    blocks = ["WEBVTT", ""]
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        blocks.extend(
            [
                f"{_timestamp(segment['start'], '.')} --> "
                f"{_timestamp(segment['end'], '.')}",
                text,
                "",
            ]
        )
    return "\n".join(blocks)


def render_txt(translated_text: str, segments: list[dict]) -> str:
    text = translated_text.strip()
    if not text:
        text = " ".join(
            str(segment.get("text", "")).strip()
            for segment in segments
            if str(segment.get("text", "")).strip()
        )
    return text + ("\n" if text else "")


def render_subtitles(transcript: dict, output_format: str) -> tuple[str, str]:
    segments = transcript.get("translated_segments") or []
    if not segments:
        raise ValueError("Persian translated segments are unavailable")

    if output_format == "srt":
        return render_srt(segments), "application/x-subrip; charset=utf-8"
    if output_format == "vtt":
        return render_vtt(segments), "text/vtt; charset=utf-8"
    if output_format == "txt":
        return (
            render_txt(transcript.get("translated_text", ""), segments),
            "text/plain; charset=utf-8",
        )
    raise ValueError("Unsupported subtitle format")
