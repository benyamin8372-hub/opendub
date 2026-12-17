# OpenDub Android

Native Android application built with Kotlin and Jetpack Compose.

## Current online workflow

1. Select a video using Android's document picker.
2. Extract its existing audio track into a temporary M4A file on the device.
3. Upload the audio to the configured OpenDub HTTPS server.
4. Poll the job endpoint while the server runs faster-whisper and English-to-Persian translation.
5. Download the generated Persian SRT and save it through Android's document picker.

The app does not currently perform speech recognition or translation on-device. Video files are not uploaded; only the extracted audio is sent to the configured server. The temporary audio file is deleted from the app cache after a successful upload. If upload or processing fails, the user sees an error message.

## Server configuration

Enter the deployed server base URL in the app, for example `https://opendub.example.com`. The app intentionally requires HTTPS and does not include a production server address. The server must implement the API documented in `apps/server/README.md`.

## Important limitations

- This is an integration prototype, not a production-ready public release.
- The UI currently displays textual processing states, not a precise percentage.
- Processing can take a long time depending on video duration and server hardware.
- The current backend keeps jobs in memory; server restarts lose active jobs and results.
- Authentication, user quotas, upload abuse protection, and production deployment hardening are still required.
- The app currently downloads SRT. VTT and TXT are available in the server API but are not yet exposed in the Android UI.

## Build checks

The pull-request workflow `.github/workflows/android-ci.yml` compiles the Kotlin sources without publishing an APK artifact.
