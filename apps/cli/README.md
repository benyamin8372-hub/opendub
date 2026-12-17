# OpenDub CLI

## Commands

Render existing subtitle segments:

```bash
opendub render segments.json --format srt
```

Transcribe a local audio or video file into timestamped English JSON:

```bash
opendub transcribe ./video.mp4
opendub transcribe ./lecture.mkv --model small --out ./lecture.en.json
```

The transcribe command requires **FFmpeg** on PATH and the local Python
runtime described in [the ASR setup guide](../../packages/models/README.md).
FFmpeg extracts mono 16 kHz PCM audio into a temporary WAV file; the temporary
file is removed after transcription. faster-whisper runs locally. Its model
must be cached already for a fully offline first run.

Supported model names: `tiny`, `base`, `small`, `medium`, `large-v3`.
The default is `base` on CPU with `int8` compute.

The JSON output contains the source language, duration, model name, and
segments with start/end times in seconds. This command does not yet translate
the transcript or fetch media from URLs.
