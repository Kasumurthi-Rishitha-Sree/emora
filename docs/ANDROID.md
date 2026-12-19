# EMORA Android app

The Android app is made with Capacitor. It packs the same React frontend as the
website into an Android app, and the app talks to the EMORA backend over the internet.
There is one codebase: a change in `frontend/src` goes to both the website and the app.

## What you need

- Node.js 22 or newer
- Android Studio (current version; it includes the Android SDK and Java)
- Git

## First time

```bash
git clone https://github.com/Kasumurthi-Rishitha-Sree/emora.git
cd emora
git switch frontend-redesign
cd frontend
npm install
```

## Tell the app where the backend is

Create the file `frontend/.env.production.local` with one line:

```
VITE_BACKEND_URL=https://your-backend.onrender.com
```

This address is baked into the app when it is built. No passwords or keys go here.

**Testing with a backend on a laptop.** A phone cannot reach `localhost` on a laptop.
Put the phone and laptop on the same Wi-Fi, find the laptop's IP address
(`ipconfig` on Windows, `ipconfig getifaddr en0` on Mac), and use:

```
VITE_BACKEND_URL=http://192.168.x.x:8000
```

Then start the backend so other devices can reach it:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The Android emulator can use `http://10.0.2.2:8000` to reach the laptop it runs on.

## Build and run

```bash
cd frontend
npm run android:sync     # builds the website and copies it into the android/ project
npm run android:open     # opens the android/ folder in Android Studio
```

In Android Studio wait for "Gradle sync" to finish (the first time downloads a lot),
pick a phone or emulator at the top and press the green Run button.

Every time the frontend code changes, run `npm run android:sync` again before Run.

## Backend setting

The backend must allow the app's origin. `CORS_ORIGINS` already includes
`https://localhost` and `capacitor://localhost` by default. If `CORS_ORIGINS` is set on
Render, add those two to it.

## Permissions

The app asks for the camera and microphone (live session) and location (SOS) the first
time they are used. They are declared in `android/app/src/main/AndroidManifest.xml`.

## Making an APK to share

Android Studio: Build > Build App Bundle(s) / APK(s) > Build APK(s). The file appears in
`frontend/android/app/build/outputs/apk/debug/`. For the Play Store, use
Build > Generate Signed App Bundle and keep the signing key file safe and out of git.

## Notes

- Browser face analysis: run `backend/scripts/prepare_browser_face_model.py` before
  `npm run android:sync` so the model files in `frontend/public/models/face/` go inside
  the app (this makes the app larger).
- Website changes after release: backend changes reach the app at once; frontend
  changes need a new app build.
