# Contributing to OpenDub

Thanks for helping build OpenDub.

## Principles

- Keep the first release focused on English → Persian.
- Prefer local processing and privacy-preserving defaults.
- Keep core logic pure; put filesystem, process, and network I/O at the edges.
- Add a test and a short usage example for each feature.
- Avoid introducing dependencies without a clear reason.

## Development setup

- Node.js 20+
- pnpm 9+

```bash
pnpm install
pnpm test
pnpm build
```

## Pull requests

1. Keep changes small and focused.
2. Add or update tests and documentation.
3. Use Conventional Commit messages (for example, `feat(core): add subtitle renderer`).
4. Explain what was tested and list any known limitations.

## Good first contributions

- More subtitle timestamp edge-case tests.
- Persian subtitle quality evaluation examples with permission-cleared text.
- Documentation for supported local model adapters.
