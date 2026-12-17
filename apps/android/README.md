# OpenDub Android

Native Android application built with Kotlin and Jetpack Compose.

## Current online workflow

1. Configure the OpenDub HTTPS server URL.
2. Register a username/password account or log in.
3. Select a video using Android's document picker.
4. Extract its existing audio track into a temporary M4A file on the device.
5. Upload the audio to the authenticated OpenDub server.
6. Poll the owned job while the server runs faster-whisper and English-to-Persian translation.
7. Choose SRT, WebVTT, or TXT output and save the translated subtitles through Android's document picker.
8. Reopen recent completed jobs from the account's history, download their subtitles again, or delete completed/failed results from the account history.

The app does not perform speech recognition or translation on-device. Video files are not uploaded; only the extracted audio is sent to the server after the user confirms the upload/retention notice. The temporary audio file is streamed with a fixed content length and deleted from the app cache after upload attempts complete. The app rejects extracted audio larger than 250 MiB before upload.

## Privacy and consent

Before processing each newly selected video, the user must confirm that only the extracted audio is uploaded to the HTTPS server. The current backend removes raw audio after ASR in the normal processing path and retains completed job metadata and translated text for 24 hours by default. See `docs/PRIVACY.md` and `docs/TERMS.md` for the development-stage data handling notes; these documents still require legal/operational review before public launch.

## Account and token security

- Accounts use the server's username/password endpoints.
- The bearer token is encrypted using AES-GCM with a non-exportable key stored in Android Keystore.
- Only encrypted token bytes and the account name are written to app-private preferences.
- The token is sent over HTTPS in the `Authorization: Bearer` header for upload, job polling, and subtitle download.
- Logging out clears the local encrypted token and attempts to revoke the server session.
- Expired/revoked sessions are cleared after the server returns HTTP 401; the user must log in again.
- The app does not embed a shared API key or server administrator secret.

Do not use a self-hosted server over plain HTTP. The app rejects non-HTTPS server URLs and cleartext traffic is disabled in the Android manifest.

## Server configuration

Enter the deployed server base URL in the app, for example `https://opendub.example.com`. No production server address or account credentials are embedded in the application. The server must implement the account and job APIs documented in `apps/server/README.md`.

## Important limitations

- This remains an integration prototype, not a production-ready public release.
- Account deletion is available from the app's account section, requires the current password, and is blocked while processing jobs remain active. Deletion removes the account's server sessions and stored results.
- Password recovery and email verification are not implemented by the current server.
- The UI displays textual processing states, not a precise percentage.
- Processing duration depends on audio length and server hardware.
- The backend currently keeps job queue, job metadata, and transcripts in process memory; server restarts lose active jobs and completed results.
- Job history loads 20 records at a time and supports loading older records through the server cursor; search and filtering are not implemented.
- Account deletion and password recovery are not implemented.
- Server HTTPS ingress, durable job storage, distributed rate limiting, monitoring, and measured capacity remain required before public launch.

## Build checks

The pull-request workflow `.github/workflows/android-ci.yml` compiles the Kotlin sources without publishing an APK artifact.
