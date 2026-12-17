# OpenDub (هم‌زبان)

**Local-first English → Persian subtitles and dubbing.**

OpenDub generates natural Persian subtitles from English audio and video while keeping media on the user's device by default.

## Project status

OpenDub is in early development. The first milestone provides validated subtitle rendering (SRT, WebVTT, TXT). The next milestone adds a local English speech-recognition adapter powered by faster-whisper.

## Scope

- English → Persian only.
- Local-first processing; no account or telemetry.
- Pluggable speech recognition and translation adapters.
- Persian SRT, WebVTT, and plain-text transcript output.
- MIT licensed.

## Development

Requirements: Node.js 20+, pnpm 9+.

```bash
pnpm install
pnpm test
pnpm build
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.
See [packages/models](packages/models/README.md) for the local ASR adapter.

## License

MIT. See [LICENSE](LICENSE).
