# Afterlight

Afterlight turns a photo into a living portrait/object made from glowing particles. It is an offline-first Capacitor Android app: subject isolation runs locally with U²-Net small through ONNX Runtime Web; the photo is never uploaded.

## Source

The complete Vite + Capacitor project is in [afterlight-v2-source.zip](./afterlight-v2-source.zip). Extract it to inspect the app source, shaders, segmentation pipeline, and native configuration.

## Build an Android APK from GitHub

1. Open **Actions → Build Afterlight APK**.
2. Select **Run workflow** (or push a new source archive to `main`).
3. Download the `afterlight-debug-apk` artifact from the completed run.
4. Install `app-debug.apk` on your Android phone.

The workflow installs Node.js and Java, downloads the pinned U²-Net model, verifies its SHA-256, copies ONNX Runtime WASM assets into the web bundle, generates the Capacitor Android project, and builds a debug APK.

## What the app does

- Pick one photo with Android's system Photo Picker.
- Isolate the most salient subject locally; remove the background to transparency and crop with a little breathing room.
- Assemble the subject from 42k–100k GPU particles over about 5.25 seconds.
- Keep the result alive with shimmer, breathing, and touch repulsion.
- Replay, choose another photo, or save the rendered particle image.
- Pause rendering when Android backgrounds the app.

## Important limitations

U²-Net is a salient-subject model, not a perfect portrait matting model. It works best when there is one clear foreground subject; hair, transparent petals, cluttered scenes, and multiple overlapping subjects can produce imperfect masks. When confidence checks fail, the app retains the full image instead of applying a destructive crop.

The current Android save target is the app's Documents/Afterlight folder (not automatically added to the public Photos gallery). The source QA report records what has and has not been executed; a real Android-device test is still required for GPU performance and model quality.

## Privacy

No account, analytics, photo upload, or backend is included. Subject inference happens locally with model/runtime files packaged in the app after the first build.

See `afterlight-v2-source.zip` for source notices and licenses.