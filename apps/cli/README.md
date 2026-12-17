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

Translate a timestamped English transcript into Persian SRT:

```bash
opendub translate ./video.en.json --model <your-local-model-name>
opendub translate ./video.en.json --model <your-local-model-name> --endpoint http://127.0.0.1:1234/v1
```

The translation command defaults to a local OpenAI-compatible endpoint at
`http://127.0.0.1:1234/v1`. Start a local model server first and choose its
loaded model name with `--model`. No API key is needed for a local endpoint.
For a remote compatible endpoint, pass `--endpoint` and set
`OPENDUB_TRANSLATION_API_KEY` in the environment. The API key is never
accepted as a command-line argument.

The translator requests one Persian text per input segment and preserves the
original timestamps exactly. The default output is `video.en.fa.srt`.
Translation quality depends on the selected model; OpenDub does not bundle
or download translation model weights.

Run the complete local English-to-Persian subtitle pipeline with one command:

```bash
opendub dub ./video.mp4 --translation-model <your-local-model-name>
opendub dub ./video.mp4 --translation-model <your-local-model-name> --asr-model small --out ./video.fa.srt
```

The `dub` command runs the existing `transcribe` and `translate` command
implementations in sequence. It stores the intermediate English transcript in
a temporary directory and removes it when the pipeline finishes, including
when a step fails. The default ASR model is `base`; the translation model
name is required because it depends on the model loaded by your local
OpenAI-compatible server. Use `--endpoint` to select another server URL.
The default final filename is `video.fa.srt`.

All prerequisites and offline caveats described above still apply: FFmpeg,
the faster-whisper Python environment and cached ASR model, plus a running
translation server with a suitable English-to-Persian model.
