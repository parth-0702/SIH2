# Netra-Screen patient Android app

The installable release review APK is `build/app/outputs/flutter-apk/app-release.apk`. Build it with `flutter build apk --release --dart-define=API_BASE_URL=https://netrascreen.onrender.com`. It connects to that HTTPS Flask API. The current release build is signed with the repository's debug signing configuration for review; replace it with a protected release key before public distribution. See `../docs/PATIENT_APP_HANDOFF.md` for deployment and security details.

## Local preview account

A separate **emulator-only** APK, `build/app/outputs/flutter-apk/app-demo-debug.apk`, connects to a local synthetic backend at `http://10.0.2.2:5001`. It is for browsing the app before the Render API and email invitations are deployed.

1. From the repository root, install `tests/patient_requirements.txt` in the backend Python environment and run `python tests/patient_demo_server.py`. Keep that terminal running while previewing the app.
2. Start an Android emulator, then install `app-demo-debug.apk` with `adb install -r patient_app/build/app/outputs/flutter-apk/app-demo-debug.apk`.
3. Sign in with email `try@gmail.com` and password `12345678`.

Every case, plan, and record in this local preview is synthetic. It is stored only in memory and disappears when the server stops. The demo credentials do not work on Render or in the production review APK. Do not deploy the demo server.

The launcher icon, startup splash, sign-in page, app header, and in-app loading states use the same Netra-Screen eye symbol as the web app. The symbol is kept in `assets/brand/netra-symbol.svg`; `tool/generate_brand_icons.py` regenerates the Android icon sizes and Flutter bitmap from that geometry. The current `app-demo-debug.apk` includes the updated branding and still requires the local demo server on an Android emulator.

To rebuild the demo APK from source, run `flutter build apk --debug --dart-define=API_BASE_URL=http://10.0.2.2:5001` from `patient_app`, then copy the output to the `app-demo-debug.apk` name. The Android debug manifest permits this local HTTP connection; production builds require HTTPS.
