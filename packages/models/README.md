# Local ASR adapter

This package defines the OpenDub speech-recognition contract and its local
faster-whisper adapter. The first release is intentionally English-only.

## Install the Python runtime

Use a virtual environment and install the optional ASR dependency:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r packages/models/requirements-asr.txt
```

The faster-whisper model is downloaded by CTranslate2 on first use and cached
locally. After the model is cached, transcription can run without an internet
connection. Choose a model size that fits the device; `base` with CPU/`int8`
is the default starting point.

## TypeScript adapter

```ts
import { FasterWhisperAdapter } from "@opendub/models";

const asr = new FasterWhisperAdapter({
  workerPath: "packages/models/python/worker.py",
  model: "base",
  device: "cpu",
  computeType: "int8"
});

const result = await asr.transcribe({ mediaPath: "./sample.wav" });
console.log(result.segments);
```

The worker emits JSON only on stdout. Diagnostics go to stderr. TypeScript
validates every result with Zod before returning it to the pipeline.

## Output contract

Each segment contains `start`, `end`, and `text`. Times are seconds from
the beginning of the media. The result also includes detected duration,
the fixed source language (`en`), and the selected model.

## Current limitations

- The adapter accepts a local media path; source fetching and explicit FFmpeg
  extraction are separate pipeline steps.
- The model is English-only by design for this milestone.
- GPU support is optional; CPU/`int8` is the portable default.
