# Projeto Noct — Cliente Android (`com.faixa.luna0048`)

## Especificação Aplicada
- **Namespace & ApplicationId**: `com.faixa.luna0048`
- **SDKs**: `minSdk = 26`, `targetSdk = 35`, `compileSdk = 35`
- **ABI & JVM**: `arm64-v8a`, `JavaVersion.VERSION_17`, `jvmTarget = "17"`
- **UI**: Jetpack Compose (`compose-bom:2024.10.01`) + Material 3
- **IA Embarcada**: `dev.ffmpegkit-maintained:llama-android:0.1.1`
- **Manifest**: `android:usesCleartextTraffic="true"` e `android:extractNativeLibs="true"`
- **Atualização de Build**: Sempre incremente `versionCode` em `app/build.gradle.kts` antes de gerar um novo APK.
