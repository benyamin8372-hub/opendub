# OpenDub (هم‌زبان)

**Local-first English → Persian subtitles and dubbing.**

OpenDub is an open-source project for generating natural Persian subtitles from English audio and video while keeping media on the user's device by default.

## Current status

The project is in its initial development stage. The first milestone is a tested subtitle-rendering core and a small CLI. Local speech recognition and translation adapters will be added in subsequent milestones; this repository does not yet claim end-to-end transcription.

## v0.1 direction

- English → Persian only.
- Local-first processing; no account or telemetry.
- Pluggable speech recognition and translation adapters.
- Persian SRT, WebVTT, and plain-text transcript output.
- MIT licensed.

## Development

Requirements: Node.js 20+ and pnpm 9+.

```bash
pnpm install
pnpm test
pnpm build
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development workflow.

## License

MIT. See [LICENSE](LICENSE).
