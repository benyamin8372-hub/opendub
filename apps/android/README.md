# OpenDub Android

Native Android application module built with Kotlin and Jetpack Compose.

## Current status

This is an initial UI/build scaffold only. It does not yet select or process media, run speech recognition, translate text, download models, or produce subtitle files.

## Architecture direction

- Native Android UI: Kotlin + Jetpack Compose.
- On-device speech recognition and English-to-Persian translation are planned.
- Model files will be downloaded separately from the APK and then used offline.
- The existing TypeScript CLI and subtitle core remain in the repository.

## Build

Open the repository root in a compatible Android Studio release and sync the Gradle project. The Android module path is apps/android.

The Gradle wrapper properties are included. If wrapper scripts are not present in your checkout, generate them from a compatible Gradle installation or Android Studio.

## Compatibility

minSdk is currently set to API 24 as an initial engineering baseline, not a promise that every device at this API level can run the AI models. Real-device performance and the final supported-device range must be established through testing.
