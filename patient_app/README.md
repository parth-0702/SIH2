# Netra-Screen patient Android app

Run these commands from `patient_app` with Flutter and the Android SDK installed.

```powershell
flutter pub get
flutter analyze
flutter test
flutter build apk --release --dart-define=API_BASE_URL=https://netrascreen.onrender.com
```

Install `build/app/outputs/flutter-apk/app-release.apk` on Android 8 or later. The hosted app needs a patient invitation or an existing patient account. To verify connectivity, check that `/healthz` returns `ok` and `/readyz` returns `ready` on the configured server. A sleeping host can take more than a minute to start.

### Signing for distribution

Release builds require signing credentials. Gradle looks first for the ignored file `android/key.properties`, then for `.netrascreen-signing/upload.properties` under the current user's home directory. The first-release key on this machine uses the second location. For another build machine, restore the same upload key and supply these values. Use forward slashes in Windows paths.

```properties
storeFile=C:/secure/netra-upload.jks
storePassword=REPLACE_LOCALLY
keyAlias=REPLACE_LOCALLY
keyPassword=REPLACE_LOCALLY
```

Keep both files out of source control. Back up the keystore and password in protected storage. Only the public upload certificate may be shared. Build with `flutter build appbundle --release --dart-define=API_BASE_URL=https://netrascreen.onrender.com` for Play distribution. Verify the certificate against the registered upload key. A different signing certificate prevents an in-place upgrade. Sync pending entries before removing a review build.

Deploy the matching backend before testing password recovery. Verify that the old session is rejected, a fresh login works, and reminders and private screens close when the old session expires. Test camera permission denial, Health Connect, notifications, offline saves and reconnection on a device with synthetic records. See [the handoff guide](../docs/PATIENT_APP_HANDOFF.md).

## Local preview account

A separate **emulator-only** APK, `build/app/outputs/flutter-apk/app-demo-debug.apk`, connects to a local synthetic backend at `http://10.0.2.2:5001`. It is for browsing the app before the Render API and email invitations are deployed.

1. From the repository root, install `tests/patient_requirements.txt` in the backend Python environment and run `python tests/patient_demo_server.py`. Keep that terminal running while previewing the app.
2. Start an Android emulator, then install `app-demo-debug.apk` with `adb install -r patient_app/build/app/outputs/flutter-apk/app-demo-debug.apk`.
3. Sign in with email `try@gmail.com` and password `12345678`.

Every case, plan, and record in this local preview is synthetic. It is stored only in memory and disappears when the server stops. The demo credentials do not work on Render or in the production review APK. Do not deploy the demo server.

The launcher icon, startup splash, sign-in page, app header, and in-app loading states use the same Netra-Screen eye symbol as the web app. The symbol is kept in `assets/brand/netra-symbol.svg`; `tool/generate_brand_icons.py` regenerates the Android icon sizes and Flutter bitmap from that geometry. The current `app-demo-debug.apk` includes the updated branding and still requires the local demo server on an Android emulator.

To rebuild the demo APK from source, run `flutter build apk --debug --dart-define=API_BASE_URL=http://10.0.2.2:5001` from `patient_app`, then copy the output to the `app-demo-debug.apk` name. The Android debug manifest permits this local HTTP connection; production builds require HTTPS.
