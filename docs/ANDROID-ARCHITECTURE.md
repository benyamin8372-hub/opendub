# Android Offline Architecture (Planning)

## Product target

OpenDub's public-facing target is an Android APK that converts English speech in a user-selected video into Persian subtitles. The primary workflow must run locally on the device after the required model files have been downloaded.

The APK should be installable on a broad range of Android phones. This is a compatibility goal, not a promise that every device can run the same model or achieve the same speed and accuracy.

## User experience

1. Install a relatively small APK.
2. On first launch, inspect Android version, available storage, and device capabilities.
3. Offer compatible ASR and translation model profiles with approximate download sizes and storage requirements.
4. Download the selected model files. This is the only required online setup step.
5. Verify downloaded files before activation using SHA-256 checksums from a trusted model manifest.
6. Select a local video, choose subtitle options, and start processing.
7. Run media extraction, English speech recognition, English-to-Persian translation, and subtitle rendering on-device.
8. Export SRT (and later VTT/TXT) to a user-selected location.
9. Once model setup is complete, the core workflow must not require network access.

## Proposed logical architecture

- **Android application layer:** file picker, permissions, model manager, progress reporting, cancellation, background-work policy, and export.
- **Media adapter:** extract audio from supported local video formats and normalize it for ASR. The current desktop FFmpeg process integration is not directly reusable on Android.
- **ASR runtime adapter:** a replaceable interface for local English speech recognition. Keep model/runtime details out of subtitle-core contracts.
- **Translation runtime adapter:** a replaceable interface for local English-to-Persian translation. It must support constrained output and validate one translation per input segment.
- **Shared subtitle core:** segment validation, timestamp preservation, ordering, Persian text handling, and SRT/VTT/TXT rendering.
- **Model manager:** model catalogue, download/resume, checksum verification, versioning, storage checks, and safe model activation.

## Device compatibility strategy

Use capability-based profiles rather than a single mandatory model:

- **Entry-level:** smallest supported models, conservative memory use, shorter processing batches, and an explicit slower-processing notice.
- **Mid-range:** balanced model profile.
- **High-end:** larger or higher-quality model profile when memory and acceleration are available.

The app must check actual runtime capabilities and memory/storage constraints. Do not infer compatibility from marketing labels alone. If a device cannot run a supported local profile reliably, explain the limitation instead of silently switching to a cloud service.

## Offline and privacy requirements

- No account, API key, or cloud inference is required for the core workflow.
- No video, audio, transcript, or translation text is uploaded.
- Network access is used only for explicitly requested model/catalogue downloads and app updates.
- Model downloads must be resumable where practical and integrity-checked before use.
- The app must remain usable in airplane mode after model setup.
- Temporary audio and intermediate transcript files must be cleaned up on success, cancellation, and failure.

## Important implementation constraints

The current repository is a TypeScript/Node.js desktop-oriented monorepo. Its ASR adapter launches a Python worker with child-process spawning, and the CLI invokes FFmpeg as a process. Those execution paths cannot simply be packaged into an APK and assumed to work on Android.

The Android implementation therefore needs Android-compatible media and inference integrations behind adapters. The existing TypeScript subtitle core can be evaluated for reuse, but the mobile runtime boundary must be designed explicitly. Do not port the Python worker or choose an inference engine until a small device benchmark validates memory use, latency, model size, and licensing.

## Quality gates before choosing models

Create a representative English audio/video evaluation set and measure:

- English ASR word error rate and timestamp quality.
- Persian translation adequacy, fluency, and consistency.
- Segment regrouping and subtitle readability.
- Peak memory, processing time, battery impact, and thermal behavior on low-, mid-, and high-capability devices.
- APK size and model download size.
- License and redistribution terms for every runtime and model.

## Delivery milestones

1. **Architecture and feasibility:** select candidate Android media and inference runtimes; document supported Android API levels and minimum device capabilities.
2. **Technical spike:** prove local audio extraction, one ASR model, one Persian translation model, and SRT export on a real Android device.
3. **Device matrix:** benchmark at least one entry-level, one mid-range, and one high-end device before making compatibility claims.
4. **Model manager:** implement catalogue, download/resume, checksums, storage checks, and model versioning.
5. **Android MVP:** deliver the complete offline English-to-Persian subtitle workflow.
6. **Public release:** publish clear model sizes, supported devices, privacy behavior, limitations, and licenses.

## Decisions intentionally left open

- Android UI stack (native Android/Kotlin versus a cross-platform shell).
- Android-compatible ASR runtime and model family.
- Persian-capable local translation runtime and model family.
- Exact minimum Android version and minimum RAM.
- Model catalogue hosting and update mechanism.

These decisions require a working technical spike and measurements. Do not claim universal device support or fully offline operation until the workflow has been verified on physical devices.