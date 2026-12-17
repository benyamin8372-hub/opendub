# OpenDub Android

Native Android application module built with Kotlin and Jetpack Compose.

## Current status

This is an initial UI/build scaffold only. It does not yet select or process media, run speech recognition, translate text, download models, or produce subtitle files.

## Architecture direction

- Native Android UI: Kotlin + Jetpack Compose.
- On-device speech recognition and English-to-Persian translation are planned.
- Model files will be downloaded separately from the APK and then used offline.
- The existing TypeScript CLI and subtitle core remain in the repository.

## Build locally

Open the repository root in a compatible Android Studio release and sync the Gradle project. The Android module path is `apps/android`.

The repository currently includes Gradle wrapper properties but not the wrapper scripts/JAR. Until those are added, use a local Gradle 9.6.0 installation and run:

```bash
gradle :apps:android:assembleDebug
```

## CI build

The GitHub Actions workflow at `.github/workflows/android-apk.yml` builds the debug APK on pushes to `feat/android-native-foundation` and on manual workflow dispatch. Successful builds upload an artifact named `opendub-debug-apk` (retained for 14 days).

## Compatibility

minSdk is currently set to API 24 as an initial engineering baseline, not a promise that every device at this API level can run the AI models. Real-device performance and the final supported-device range must be established through testing.
